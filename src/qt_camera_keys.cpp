#include "camera.h"
#include "detector.h"
#include <QApplication>
#include <QDateTime>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QLabel>
#include <QPainter>
#include <QPushButton>
#include <QSocketNotifier>
#include <QFontDatabase>
#include <QVBoxLayout>
#include <linux/input.h>
#include <future>

class Window : public QWidget {
    Camera camera;
    ncnn::Net scrfd, yunet;
    std::future<std::vector<Face>> pending;
    unsigned generation = 0, submitted = 0;
    int mode = 0, keys = -1;
    bool detecting = true, stats = true;
    QLabel preview, status, feedback;
    QPushButton pause, shot, model, metrics, quit{"退出"};
    QImage current;
    std::vector<Face> faces;
    QElapsedTimer timer;
    int frames = 0, detections = 0;
    QString rates;
    struct Mode {
        QString name;
        int size;
        bool yunet;
    };
    const QList<Mode> modes{{"SCRFD 320", 320, false}, {"SCRFD 160", 160, false},
                            {"YuNet 640", 640, true}, {"SCRFD 640", 640, false}};
    QList<int> codes;

    QString action(int index) const {
        switch (index) {
        case 0: return detecting ? "暂停检测" : "恢复检测";
        case 1: return "拍照";
        case 2: return "切换模型";
        default: return stats ? "隐藏统计" : "显示统计";
        }
    }

    void updateButtons() {
        int index = 0;
        for (auto button : {&pause, &shot, &model, &metrics}) {
            QString label = action(index);
            if (index < codes.size())
                label += QString("\n键码 %1").arg(codes[index]);
            button->setText(label);
            ++index;
        }
    }

    void resetDetection() {
        ++generation;
        faces.clear();
        updateButtons();
        frames = detections = 0;
        rates.clear();
        timer.start();
    }

    void frame() {
        QImage image;
        if (!camera.readFrame(image)) {
            qCritical() << QStringLiteral("摄像头读取失败") << strerror(errno);
            QApplication::exit(3);
            return;
        }
        if (image.isNull()) return;
        if (pending.valid() && pending.wait_for(std::chrono::milliseconds(0)) == std::future_status::ready) {
            try {
                auto result = pending.get();
                if (submitted == generation) {
                    faces = std::move(result);
                    ++detections;
                }
            } catch (const std::exception& error) {
                qCritical() << error.what();
                QApplication::exit(4);
                return;
            }
        }
        if (detecting && !pending.valid()) {
            submitted = generation;
            const Mode selected = modes[mode];
            pending = std::async(std::launch::async, [this, image, selected] {
                if (selected.yunet) return detect_yunet(yunet, image);
                return detect_scrfd(scrfd, image, selected.size);
            });
        }
        current = image.convertToFormat(QImage::Format_RGB32);
        QPainter painter(&current);
        painter.setPen(QPen(Qt::green, 2));
        for (const Face& face : faces)
            painter.drawRect(QRectF(face.x, face.y, face.width, face.height));
        painter.end();
        preview.setPixmap(QPixmap::fromImage(current).scaled(preview.size(), Qt::KeepAspectRatio));
        ++frames;
        const auto ms = timer.elapsed();
        if (ms >= 2000) {
            rates = QString("预览 %1 帧/秒    检测 %2 次/秒")
                .arg(frames * 1000.0 / ms, 0, 'f', 1).arg(detections * 1000.0 / ms, 0, 'f', 1);
            qInfo() << modes[mode].name << (detecting ? QStringLiteral("检测中") : QStringLiteral("已暂停")) << rates << QStringLiteral("人脸数") << faces.size();
            frames = detections = 0;
            timer.restart();
        }
        const QString state = detecting ? QString("人脸 %1").arg(int(faces.size())) : QString("检测已暂停");
        status.setText(modes[mode].name + "    " + state + "    " + (stats ? rates : QString()));
    }

    void openKeys(QString path) {
        if (path.isEmpty()) {
            for (const QString& node : QDir("/sys/class/input").entryList({"event*"}, QDir::Dirs)) {
                QFile name("/sys/class/input/" + node + "/device/name");
                if (name.open(QIODevice::ReadOnly) && name.readLine().trimmed() == "gpio-keys") {
                    path = "/dev/input/" + node;
                    break;
                }
            }
        }
        keys = ::open(path.toLocal8Bit().constData(), O_RDONLY | O_NONBLOCK);
        if (keys < 0) {
            feedback.setText("实体按键不可用，请使用屏幕按钮");
            qWarning() << feedback.text() << path;
            return;
        }
        const auto mapping = qgetenv("FACE_KEYS");
        if (!mapping.isEmpty()) {
            for (const auto& code : mapping.split(',')) {
                bool ok = false;
                const int value = code.toInt(&ok);
                if (!ok || value <= 0 || value > KEY_MAX || codes.contains(value)) break;
                codes.append(value);
            }
            if (codes.size() != 4 || mapping.count(',') != 3) {
                codes.clear();
                feedback.setText("按键配置无效，请设置四个不同的键码");
            }
        } else {
            unsigned char bits[KEY_MAX/8 + 1]{};
            if (ioctl(keys, EVIOCGBIT(EV_KEY, sizeof bits), bits) >= 0) {
                for (int i = 1; i <= KEY_MAX && codes.size() < 4; ++i)
                    if (bits[i/8] & (1 << (i%8))) codes.append(i);
            }
        }
        if (feedback.text().isEmpty())
            feedback.setText(codes.size() == 4 ? "按下实体键可查看对应功能" : "部分功能仅支持屏幕操作");
        qInfo() << path << QStringLiteral("暂停或恢复、拍照、切换模型、统计") << codes;
        auto notifier = new QSocketNotifier(keys, QSocketNotifier::Read, this);
        connect(notifier, &QSocketNotifier::activated, this, [this, notifier] {
            input_event event{};
            ssize_t count;
            while ((count = ::read(keys, &event, sizeof event)) == sizeof event) {
                if (event.type != EV_KEY || event.value != 1) continue;
                const int index = codes.indexOf(event.code);
                feedback.setText(QString("键码 %1   %2").arg(event.code)
                                 .arg(index < 0 ? QString("未绑定") : action(index)));
                qInfo() << feedback.text();
                switch (index) {
                case 0: pause.click(); break;
                case 1: shot.click(); break;
                case 2: model.click(); break;
                case 3: metrics.click(); break;
                }
            }
            if (count == 0 || (count < 0 && errno != EAGAIN && errno != EINTR)) {
                notifier->setEnabled(false);
                codes.clear();
                updateButtons();
                feedback.setText("实体按键已断开");
            }
        });
    }

public:
    Window() {
        auto layout = new QVBoxLayout(this);
        layout->setContentsMargins(8, 6, 8, 6);
        layout->setSpacing(4);
        auto header = new QHBoxLayout;
        header->addWidget(new QLabel("实时人脸检测"));
        header->addStretch();
        header->addWidget(new QLabel("崔晓耕  2024211918      邱玉玺  2024211664"));
        layout->addLayout(header);
        preview.setAlignment(Qt::AlignCenter);
        preview.setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Ignored);
        layout->addWidget(&preview, 1);
        status.setAlignment(Qt::AlignCenter);
        feedback.setAlignment(Qt::AlignCenter);
        layout->addWidget(&status);
        layout->addWidget(&feedback);
        auto buttons = new QHBoxLayout;
        for (auto button : {&pause, &shot, &model, &metrics, &quit}) buttons->addWidget(button);
        layout->addLayout(buttons);
        setStyleSheet("QWidget{background:#101922;color:white;font-size:16px} QPushButton{background:#205a65;padding:5px;border-radius:4px} QPushButton:pressed{background:#337e88}");
        connect(&pause, &QPushButton::clicked, this, [this] {
            detecting = !detecting;
            resetDetection();
        });
        connect(&model, &QPushButton::clicked, this, [this] {
            mode = (mode + 1) % modes.size();
            resetDetection();
        });
        connect(&metrics, &QPushButton::clicked, this, [this] { stats = !stats; updateButtons(); });
        connect(&quit, &QPushButton::clicked, this, &QWidget::close);
        connect(&shot, &QPushButton::clicked, this, [this] {
            const QString file = QDateTime::currentDateTime().toString("yyyyMMdd-HHmmss-zzz") + ".png";
            const bool saved = current.save(file);
            const QString result = saved ? "照片已保存 " + file : QString("照片保存失败");
            feedback.setText(codes.size() > 1 ? QString("拍照键码 %1   ").arg(codes[1]) + result : result);
            qInfo() << result;
        });
    }

    bool start(const char* device, QString keyPath) {
        scrfd.opt.num_threads = yunet.opt.num_threads = 1;
        if (!load_model(scrfd, "models/scrfd_500m.ncnn.param", "models/scrfd_500m.ncnn.bin") ||
            !load_model(yunet, "models/yunet_2023mar.ncnn.param", "models/yunet_2023mar.ncnn.bin"))
            return false;
        int fd = camera.start(device);
        if (fd < 0) {
            qCritical() << device << strerror(errno);
            return false;
        }
        openKeys(keyPath);
        resetDetection();
        auto video = new QSocketNotifier(fd, QSocketNotifier::Read, this);
        connect(video, &QSocketNotifier::activated, this, [this] { frame(); });
        return true;
    }

    ~Window() {
        if (pending.valid()) pending.wait();
        if (keys >= 0) ::close(keys);
    }
};

int main(int argc, char** argv) {
    QApplication app(argc, argv);
    const int fontId = QFontDatabase::addApplicationFont(app.applicationDirPath() + "/SimHei.ttf");
    const QStringList families = QFontDatabase::applicationFontFamilies(fontId);
    if (!families.isEmpty())
        app.setFont(QFont(families.first()));
    else
        qWarning() << QStringLiteral("未加载黑体，使用系统字体");
    Window window;
    // The course usbcamera example selects this USB camera with cvCaptureFromCAM(2).
    const char* camera = argc > 1 ? argv[1] : "/dev/video2";
    if (!window.start(camera, argc > 2 ? argv[2] : "")) return 2;
    window.showFullScreen();
    return app.exec();
}
