#include <algorithm>
#include <chrono>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

#include <QImage>
#include <QString>

#include <net.h>

namespace {

struct Face {
    float x;
    float y;
    float width;
    float height;
    float score;
};

struct InputImage {
    QImage pixels;
    float scale;
    int padding_x;
    int padding_y;
};

InputImage prepare_image(const QImage& source, int input_size, bool top_left_padding) {
    const float scale = std::min(
        static_cast<float>(input_size) / source.width(),
        static_cast<float>(input_size) / source.height());
    const int resized_width = std::max(1, static_cast<int>(std::lround(source.width() * scale)));
    const int resized_height = std::max(1, static_cast<int>(std::lround(source.height() * scale)));
    const int padding_x = top_left_padding ? 0 : (input_size - resized_width) / 2;
    const int padding_y = top_left_padding ? 0 : (input_size - resized_height) / 2;

    QImage canvas(input_size, input_size, QImage::Format_RGB888);
    canvas.fill(Qt::black);
    const QImage resized = source.scaled(
        resized_width,
        resized_height,
        Qt::IgnoreAspectRatio,
        Qt::SmoothTransformation);
    for (int row = 0; row < resized_height; ++row) {
        std::copy(
            resized.constScanLine(row),
            resized.constScanLine(row) + resized_width * 3,
            canvas.scanLine(row + padding_y) + padding_x * 3);
    }

    return {canvas, scale, padding_x, padding_y};
}

std::vector<Face> suppress_overlaps(std::vector<Face> faces, float threshold) {
    std::sort(faces.begin(), faces.end(), [](const Face& left, const Face& right) {
        return left.score > right.score;
    });

    std::vector<Face> result;
    while (!faces.empty() && result.size() < 100) {
        const Face current = faces.front();
        result.push_back(current);
        faces.erase(faces.begin());

        std::vector<Face> remaining;
        for (const Face& candidate : faces) {
            const float left = std::max(current.x, candidate.x);
            const float top = std::max(current.y, candidate.y);
            const float right = std::min(current.x + current.width, candidate.x + candidate.width);
            const float bottom = std::min(current.y + current.height, candidate.y + candidate.height);
            const float intersection = std::max(0.0f, right - left) * std::max(0.0f, bottom - top);
            const float union_area = current.width * current.height +
                                     candidate.width * candidate.height - intersection;
            const float overlap = union_area > 0.0f ? intersection / union_area : 0.0f;
            if (overlap <= threshold) {
                remaining.push_back(candidate);
            }
        }
        faces.swap(remaining);
    }
    return result;
}

bool load_model(ncnn::Net& net, const std::string& param_path, const std::string& bin_path) {
    if (net.load_param(param_path.c_str()) != 0) {
        std::cerr << "failed to load param file: " << param_path << std::endl;
        return false;
    }
    if (net.load_model(bin_path.c_str()) != 0) {
        std::cerr << "failed to load model file: " << bin_path << std::endl;
        return false;
    }
    return true;
}

std::vector<Face> detect_scrfd(ncnn::Net& net, const QImage& source, int input_size) {
    const InputImage prepared = prepare_image(source, input_size, true);
    ncnn::Mat input = ncnn::Mat::from_pixels(
        prepared.pixels.constBits(),
        ncnn::Mat::PIXEL_RGB,
        input_size,
        input_size,
        prepared.pixels.bytesPerLine());
    const float mean[3] = {127.5f, 127.5f, 127.5f};
    const float norm[3] = {1.0f / 128.0f, 1.0f / 128.0f, 1.0f / 128.0f};
    input.substract_mean_normalize(mean, norm);

    ncnn::Extractor extractor = net.create_extractor();
    if (extractor.input("input.1", input) != 0) {
        throw std::runtime_error("failed to submit SCRFD input");
    }

    const int strides[3] = {8, 16, 32};
    const char* score_names[3] = {"412", "474", "536"};
    const char* box_names[3] = {"415", "477", "539"};
    std::vector<Face> candidates;

    for (int level = 0; level < 3; ++level) {
        ncnn::Mat scores;
        ncnn::Mat boxes;
        if (extractor.extract(score_names[level], scores) != 0 ||
            extractor.extract(box_names[level], boxes) != 0) {
            throw std::runtime_error("failed to extract SCRFD output");
        }

        const int stride = strides[level];
        const int grid_width = input_size / stride;
        const int grid_height = input_size / stride;
        for (int row = 0; row < grid_height; ++row) {
            for (int col = 0; col < grid_width; ++col) {
                const int position = row * grid_width + col;
                for (int anchor = 0; anchor < 2; ++anchor) {
                    const float score = scores.channel(anchor)[position];
                    if (score < 0.50f) {
                        continue;
                    }

                    const float left_distance = boxes.channel(anchor * 4)[position] * stride;
                    const float top_distance = boxes.channel(anchor * 4 + 1)[position] * stride;
                    const float right_distance = boxes.channel(anchor * 4 + 2)[position] * stride;
                    const float bottom_distance = boxes.channel(anchor * 4 + 3)[position] * stride;
                    const float center_x = static_cast<float>(col * stride);
                    const float center_y = static_cast<float>(row * stride);
                    const float left = (center_x - left_distance) / prepared.scale;
                    const float top = (center_y - top_distance) / prepared.scale;
                    const float right = (center_x + right_distance) / prepared.scale;
                    const float bottom = (center_y + bottom_distance) / prepared.scale;
                    candidates.push_back({left, top, right - left, bottom - top, score});
                }
            }
        }
    }

    return suppress_overlaps(candidates, 0.40f);
}

std::vector<Face> detect_yunet(ncnn::Net& net, const QImage& source) {
    const int input_size = 640;
    const InputImage prepared = prepare_image(source, input_size, false);
    ncnn::Mat input = ncnn::Mat::from_pixels(
        prepared.pixels.constBits(),
        ncnn::Mat::PIXEL_RGB2BGR,
        input_size,
        input_size,
        prepared.pixels.bytesPerLine());

    ncnn::Extractor extractor = net.create_extractor();
    if (extractor.input("in0", input) != 0) {
        throw std::runtime_error("failed to submit YuNet input");
    }

    const int strides[3] = {8, 16, 32};
    std::vector<Face> candidates;
    for (int level = 0; level < 3; ++level) {
        ncnn::Mat cls;
        ncnn::Mat objectness;
        ncnn::Mat box;
        if (extractor.extract(("out" + std::to_string(level)).c_str(), cls) != 0 ||
            extractor.extract(("out" + std::to_string(level + 3)).c_str(), objectness) != 0 ||
            extractor.extract(("out" + std::to_string(level + 6)).c_str(), box) != 0) {
            throw std::runtime_error("failed to extract YuNet output");
        }

        const int stride = strides[level];
        const int grid_width = input_size / stride;
        const int grid_height = input_size / stride;
        for (int row = 0; row < grid_height; ++row) {
            for (int col = 0; col < grid_width; ++col) {
                const int position = row * grid_width + col;
                const float class_score = cls.row(position)[0];
                const float object_score = objectness.row(position)[0];
                const float score = std::sqrt(std::max(0.0f, class_score * object_score));
                if (score < 0.50f) {
                    continue;
                }

                const float* regression = box.row(position);
                const float center_x = (col + regression[0]) * stride;
                const float center_y = (row + regression[1]) * stride;
                const float width = std::exp(regression[2]) * stride;
                const float height = std::exp(regression[3]) * stride;
                const float left = (center_x - width / 2.0f - prepared.padding_x) / prepared.scale;
                const float top = (center_y - height / 2.0f - prepared.padding_y) / prepared.scale;
                candidates.push_back({left, top, width / prepared.scale, height / prepared.scale, score});
            }
        }
    }

    return suppress_overlaps(candidates, 0.45f);
}

}  // namespace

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
    if (is_scrfd && input_size != 320 && input_size != 640) {
        std::cerr << "SCRFD input size must be 320 or 640" << std::endl;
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
