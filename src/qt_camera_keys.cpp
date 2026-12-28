#include <QApplication>
#include <QImage>
#include <QLabel>
#include <QMainWindow>
#include <QPainter>
#include <QSocketNotifier>
#include <QTimer>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/videodev2.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <cerrno>
#include <cstring>

class CameraWindow : public QMainWindow {
public:
    CameraWindow() {
        label_ = new QLabel(this);
        label_->setMinimumSize(640, 480);
        label_->setAlignment(Qt::AlignCenter);
        setCentralWidget(label_);
        setWindowTitle("IMX6 人脸检测");
        open_camera("/dev/video0");
        key_fd_ = ::open("/dev/input/event4", O_RDONLY | O_NONBLOCK);
        if (key_fd_ >= 0) {
            notifier_ = new QSocketNotifier(key_fd_, QSocketNotifier::Read, this);
            connect(notifier_, &QSocketNotifier::activated, this, [this] { read_keys(); });
        }
        timer_ = new QTimer(this);
        connect(timer_, &QTimer::timeout, this, [this] { grab_frame(); });
        timer_->start(66);
    }
    ~CameraWindow() { if (camera_fd_ >= 0) ::close(camera_fd_); if (key_fd_ >= 0) ::close(key_fd_); }
private:
    void open_camera(const char* path) {
        camera_fd_ = ::open(path, O_RDWR | O_NONBLOCK);
        if (camera_fd_ < 0) { label_->setText("无法打开 /dev/video0"); return; }
        v4l2_format fmt{}; fmt.type = V4L2_BUF_TYPE_VIDEO_CAPTURE; fmt.fmt.pix.width = 640; fmt.fmt.pix.height = 480;
        fmt.fmt.pix.pixelformat = V4L2_PIX_FMT_YUYV; fmt.fmt.pix.field = V4L2_FIELD_ANY;
        if (ioctl(camera_fd_, VIDIOC_S_FMT, &fmt) < 0) { label_->setText("摄像头不支持 YUYV"); return; }
    }
    void grab_frame() {
        if (camera_fd_ < 0) return;
        unsigned char data[640 * 480 * 2]; const ssize_t n = ::read(camera_fd_, data, sizeof(data));
        if (n <= 0) return;
        QImage image(640, 480, QImage::Format_RGB888);
        for (int y = 0; y < 480; ++y) for (int x = 0; x < 640; ++x) {
            const int i = (y * 640 + x) * 2; const int yy = data[i]; const int u = data[i | 1];
            const int v = data[i + 3 - (i & 2)]; const int r = qBound(0, yy + (v - 128) * 143 / 100, 255);
            const int g = qBound(0, yy - (u - 128) * 70 / 100 - (v - 128) * 146 / 100, 255);
            const int b = qBound(0, yy + (u - 128) * 180 / 100, 255); image.setPixel(x, y, qRgb(r, g, b));
        }
        label_->setPixmap(QPixmap::fromImage(image).scaled(label_->size(), Qt::KeepAspectRatio));
    }
    void read_keys() {
        input_event event{}; while (::read(key_fd_, &event, sizeof(event)) == sizeof(event)) if (event.type == EV_KEY && event.value == 1) {
            if (event.code == KEY_0 || event.code == KEY_A) model_ = model_ == "SCRFD" ? "YuNet" : "SCRFD";
            if (event.code == KEY_ESC || event.code == KEY_Q) close();
            setWindowTitle(QString("IMX6 人脸检测 - %1").arg(model_));
        }
    }
    QLabel* label_{}; QTimer* timer_{}; QSocketNotifier* notifier_{}; int camera_fd_ = -1; int key_fd_ = -1; QString model_ = "SCRFD";
};

int main(int argc, char** argv) { QApplication app(argc, argv); CameraWindow window; window.showFullScreen(); return app.exec(); }
