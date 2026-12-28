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
#include <QTimer>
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
    QLabel preview, status;
    QPushButton pause, shot{"Capture"}, model, metrics{"Stats"}, quit{"Exit"};
    QImage current;
    std::vector<Face> faces;
    QElapsedTimer timer;
    int frames = 0, detections = 0;
    QString rates, message;
    const QStringList names{"SCRFD 320", "YuNet 640", "SCRFD 640"};
    QList<int> codes;

    void resetDetection() {
        ++generation;
        faces.clear();
        pause.setText(detecting ? "Pause" : "Resume");
        model.setText(names[mode]);
        frames = detections = 0;
        rates.clear();
        timer.start();
    }

    void frame() {
        QImage image;
        if (!camera.readFrame(image)) {
            qCritical() << "Camera disconnected" << strerror(errno);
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
            const int selected = mode;
            pending = std::async(std::launch::async, [this, image, selected] {
                if (selected == 1) return detect_yunet(yunet, image);
                return detect_scrfd(scrfd, image, selected == 0 ? 320 : 640);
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
            rates = QString("preview %1 fps   detect %2/s")
                .arg(frames * 1000.0 / ms, 0, 'f', 1).arg(detections * 1000.0 / ms, 0, 'f', 1);
            qInfo() << names[mode] << detecting << rates << "faces" << faces.size();
            frames = detections = 0;
            timer.restart();
        }
        status.setText(QString("Faces %1   %2   %3").arg(int(faces.size())).arg(stats ? rates : QString()).arg(message));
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
            message = "Keys unavailable";
            qWarning() << message << path;
            return;
        }
        const auto mapping = qgetenv("FACE_KEYS");
        if (!mapping.isEmpty()) {
            for (const auto& code : mapping.split(',')) codes.append(code.toInt());
        } else {
            unsigned char bits[KEY_MAX/8 + 1]{};
            if (ioctl(keys, EVIOCGBIT(EV_KEY, sizeof bits), bits) >= 0) {
                for (int i = 1; i <= KEY_MAX && codes.size() < 4; ++i)
                    if (bits[i/8] & (1 << (i%8))) codes.append(i);
            }
        }
        qInfo() << path << "pause/capture/model/stats" << codes;
        auto notifier = new QSocketNotifier(keys, QSocketNotifier::Read, this);
        connect(notifier, &QSocketNotifier::activated, this, [this, notifier] {
            input_event event{};
            ssize_t count;
            while ((count = ::read(keys, &event, sizeof event)) == sizeof event) {
                if (event.type != EV_KEY || event.value != 1) continue;
                qInfo() << "key" << event.code;
                switch (codes.indexOf(event.code)) {
                case 0: pause.click(); break;
                case 1: shot.click(); break;
                case 2: model.click(); break;
                case 3: metrics.click(); break;
                }
            }
            if (count == 0 || (count < 0 && errno != EAGAIN && errno != EINTR)) {
                notifier->setEnabled(false);
                message = "Keys disconnected";
            }
        });
    }

public:
    Window() {
        auto layout = new QVBoxLayout(this);
        preview.setAlignment(Qt::AlignCenter);
        preview.setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Ignored);
        layout->addWidget(&preview, 1);
        layout->addWidget(&status);
        auto buttons = new QHBoxLayout;
        for (auto button : {&pause, &shot, &model, &metrics, &quit}) buttons->addWidget(button);
        layout->addLayout(buttons);
        setStyleSheet("QWidget{background:#101922;color:white;font-size:16px} QPushButton{background:#205a65;padding:9px}");
        connect(&pause, &QPushButton::clicked, this, [this] {
            detecting = !detecting;
            resetDetection();
        });
        connect(&model, &QPushButton::clicked, this, [this] {
            mode = (mode + 1) % names.size();
            resetDetection();
        });
        connect(&metrics, &QPushButton::clicked, this, [this] { stats = !stats; });
        connect(&quit, &QPushButton::clicked, this, &QWidget::close);
        connect(&shot, &QPushButton::clicked, this, [this] {
            const QString file = QDateTime::currentDateTime().toString("yyyyMMdd-HHmmss-zzz") + ".png";
            message = current.save(file) ? "Saved " + file : "Save failed";
            qInfo() << message;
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
    Window window;
    // The course usbcamera example selects this USB camera with cvCaptureFromCAM(2).
    const char* camera = argc > 1 ? argv[1] : "/dev/video2";
    if (!window.start(camera, argc > 2 ? argv[2] : "")) return 2;
    window.showFullScreen();
    return app.exec();
}
