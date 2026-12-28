#include "detector.h"

int main(int argc, char** argv) {
    if (argc < 4 || argc > 5) {
        std::cerr << "usage: face_model_smoke <scrfd|yunet> <image> <model-directory> [scrfd-size]"
                  << std::endl;
        return 2;
    }

    const std::string model = argv[1];
    const QImage source(QString::fromLocal8Bit(argv[2]));
    if (source.isNull()) {
        std::cerr << "failed to load image: " << argv[2] << std::endl;
        return 3;
    }

    const std::string model_dir = argv[3];
    const bool is_scrfd = model == "scrfd";
    if (!is_scrfd && model != "yunet") {
        std::cerr << "model must be scrfd or yunet" << std::endl;
        return 2;
    }
    const int input_size = argc == 5 ? std::stoi(argv[4]) : 640;
    if (is_scrfd && input_size != 160 && input_size != 320 && input_size != 640) {
        std::cerr << "SCRFD 输入尺寸应为 160、320 或 640" << std::endl;
        return 2;
    }

    const std::string prefix = model_dir + "/" + (is_scrfd ? "scrfd_500m" : "yunet_2023mar");
    ncnn::Net net;
    net.opt.num_threads = 2;
    if (!load_model(net, prefix + ".ncnn.param", prefix + ".ncnn.bin")) {
        return 4;
    }

    const auto started = std::chrono::steady_clock::now();
    const std::vector<Face> faces = is_scrfd
                                        ? detect_scrfd(net, source, input_size)
                                        : detect_yunet(net, source);
    const auto finished = std::chrono::steady_clock::now();
    const double elapsed_ms = std::chrono::duration<double, std::milli>(finished - started).count();

    std::cout << "model=" << model << " input=" << (is_scrfd ? input_size : 640)
              << " faces=" << faces.size() << " elapsed_ms=" << elapsed_ms << std::endl;
    for (const Face& face : faces) {
        std::cout << face.x << ',' << face.y << ',' << face.width << ',' << face.height << ',' << face.score
                  << std::endl;
    }
    return 0;
}
