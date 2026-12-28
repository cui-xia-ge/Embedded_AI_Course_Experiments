#pragma once
#include <QImage>
#include <QDebug>
#include <linux/videodev2.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <vector>
#include <cerrno>
#include <cstring>

class Camera {
    struct Buffer {
        void* data;
        size_t length;
    };
    std::vector<Buffer> buffers;
    int fd = -1;
    v4l2_buf_type type = V4L2_BUF_TYPE_VIDEO_CAPTURE;
    v4l2_pix_format format{};
    bool streaming = false;

    bool request(unsigned long op, void* arg) {
        int result;
        do {
            result = ioctl(fd, op, arg);
        } while (result < 0 && errno == EINTR);
        return result == 0;
    }

    QImage decode(const uchar* data, size_t length) const {
        if (format.pixelformat == V4L2_PIX_FMT_MJPEG)
            return QImage::fromData(data, length, "JPEG");
        const size_t stride = qMax(format.bytesperline, format.width * 2);
        if (format.width % 2 || length < stride * (format.height - 1) + format.width * 2)
            return {};
        QImage image(format.width, format.height, QImage::Format_RGB888);
        if (image.isNull()) return {};
        for (int y = 0; y < image.height(); ++y) {
            const uchar* pair = data + y * stride;
            uchar* pixel = image.scanLine(y);
            for (int x = 0; x < image.width(); x += 2, pair += 4) {
                const int u = pair[1] - 128;
                const int v = pair[3] - 128;
                for (int offset : {0, 2}) {
                    const int luma = 298 * (pair[offset] - 16) + 128;
                    *pixel++ = qBound(0, (luma + 409*v) >> 8, 255);
                    *pixel++ = qBound(0, (luma - 100*u - 208*v) >> 8, 255);
                    *pixel++ = qBound(0, (luma + 516*u) >> 8, 255);
                }
            }
        }
        return image;
    }

public:
    Camera() = default;
    Camera(const Camera&) = delete;
    Camera& operator=(const Camera&) = delete;
    ~Camera() {
        if (streaming) request(VIDIOC_STREAMOFF, &type);
        for (const auto& buffer : buffers) munmap(buffer.data, buffer.length);
        if (fd >= 0) ::close(fd);
    }

    int start(const char* path) {
        fd = ::open(path, O_RDWR | O_NONBLOCK);
        if (fd < 0) return -1;
        for (auto code : {V4L2_PIX_FMT_YUYV, V4L2_PIX_FMT_MJPEG}) {
            v4l2_format fmt{};
            fmt.type = type;
            fmt.fmt.pix.width = 640;
            fmt.fmt.pix.height = 480;
            fmt.fmt.pix.pixelformat = code;
            fmt.fmt.pix.field = V4L2_FIELD_ANY;
            if (request(VIDIOC_S_FMT, &fmt) && fmt.fmt.pix.pixelformat == code) {
                format = fmt.fmt.pix;
                break;
            }
        }
        if (!format.width || !format.height) {
            errno = EINVAL;
            return -1;
        }
        v4l2_requestbuffers req{};
        req.type = type;
        req.memory = V4L2_MEMORY_MMAP;
        req.count = 4;
        if (!request(VIDIOC_REQBUFS, &req) || !req.count) return -1;
        for (unsigned i = 0; i < req.count; ++i) {
            v4l2_buffer buf{};
            buf.type = type;
            buf.memory = req.memory;
            buf.index = i;
            if (!request(VIDIOC_QUERYBUF, &buf)) return -1;
            void* data = mmap(nullptr, buf.length, PROT_READ | PROT_WRITE, MAP_SHARED, fd, buf.m.offset);
            if (data == MAP_FAILED) return -1;
            buffers.push_back({data, buf.length});
            if (!request(VIDIOC_QBUF, &buf)) return -1;
        }
        streaming = request(VIDIOC_STREAMON, &type);
        if (!streaming) return -1;
        qInfo() << path << format.width << format.height
                << (format.pixelformat == V4L2_PIX_FMT_YUYV ? "YUYV" : "MJPEG");
        return fd;
    }

    bool readFrame(QImage& image) {
        v4l2_buffer buf{};
        buf.type = type;
        buf.memory = V4L2_MEMORY_MMAP;
        if (!request(VIDIOC_DQBUF, &buf)) return errno == EAGAIN;
        if (buf.index >= buffers.size()) return false;
        const Buffer& mapping = buffers[buf.index];
        if (!(buf.flags & V4L2_BUF_FLAG_ERROR) && buf.bytesused <= mapping.length)
            image = decode(static_cast<const uchar*>(mapping.data), buf.bytesused);
        return request(VIDIOC_QBUF, &buf);
    }
};
