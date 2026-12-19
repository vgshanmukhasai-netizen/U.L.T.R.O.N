#include <algorithm>
#include <chrono>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

namespace {

constexpr double kPi = 3.14159265358979323846;

double rad_to_deg(double rad) {
    return rad * (180.0 / kPi);
}

void print_health() {
    std::cout << "{\"language\":\"cpp\",\"service\":\"ultron_realtime\","
              << "\"execution_mode\":\"native_binary\",\"standard\":\"c++17\","
              << "\"capabilities\":[\"2dof_ik\",\"pid_control\",\"kalman_1d\"]}" << std::endl;
}

void solve_ik(double x, double y, double l1, double l2) {
    auto t0 = std::chrono::steady_clock::now();
    double dist_sq = x * x + y * y;
    double dist = std::sqrt(dist_sq);
    double max_reach = l1 + l2;
    double min_reach = std::fabs(l1 - l2);
    bool reachable = (l1 > 0.0 && l2 > 0.0 && dist <= max_reach + 1e-9 && dist >= min_reach - 1e-9);

    std::cout << std::fixed << std::setprecision(4);
    if (!reachable) {
        auto t1 = std::chrono::steady_clock::now();
        double us = std::chrono::duration<double, std::micro>(t1 - t0).count();
        std::cout << "{\"language\":\"cpp\",\"execution_mode\":\"native_binary\","
                  << "\"reachable\":false,\"target_x\":" << x << ",\"target_y\":" << y
                  << ",\"l1\":" << l1 << ",\"l2\":" << l2
                  << ",\"distance\":" << dist << ",\"max_reach\":" << max_reach
                  << ",\"compute_us\":" << us << "}" << std::endl;
        return;
    }

    double cos_t2 = (dist_sq - l1 * l1 - l2 * l2) / (2.0 * l1 * l2);
    cos_t2 = std::max(-1.0, std::min(1.0, cos_t2));
    double theta2 = std::acos(cos_t2);
    double theta1 = std::atan2(y, x) - std::atan2(l2 * std::sin(theta2), l1 + l2 * std::cos(theta2));
    double end_x = l1 * std::cos(theta1) + l2 * std::cos(theta1 + theta2);
    double end_y = l1 * std::sin(theta1) + l2 * std::sin(theta1 + theta2);
    double err = std::hypot(end_x - x, end_y - y);

    auto t1 = std::chrono::steady_clock::now();
    double us = std::chrono::duration<double, std::micro>(t1 - t0).count();

    std::cout << "{\"language\":\"cpp\",\"execution_mode\":\"native_binary\","
              << "\"reachable\":true,\"target_x\":" << x << ",\"target_y\":" << y
              << ",\"l1\":" << l1 << ",\"l2\":" << l2
              << ",\"theta1_deg\":" << rad_to_deg(theta1)
              << ",\"theta2_deg\":" << rad_to_deg(theta2)
              << ",\"end_x\":" << end_x << ",\"end_y\":" << end_y
              << ",\"error\":" << err << ",\"compute_us\":" << us << "}" << std::endl;
}

void run_pid(double setpoint, double measured, double kp, double ki, double kd, int steps) {
    steps = std::max(1, std::min(steps, 200));
    double integral = 0.0;
    double prev_err = setpoint - measured;
    double value = measured;
    double dt = 0.1;

    std::vector<double> samples;
    samples.reserve(static_cast<size_t>(steps));
    for (int i = 0; i < steps; ++i) {
        double err = setpoint - value;
        integral += err * dt;
        double deriv = (err - prev_err) / dt;
        double ctrl = kp * err + ki * integral + kd * deriv;
        value += ctrl * dt;
        prev_err = err;
        samples.push_back(value);
    }

    std::cout << std::fixed << std::setprecision(4);
    std::cout << "{\"language\":\"cpp\",\"execution_mode\":\"native_binary\","
              << "\"setpoint\":" << setpoint << ",\"final_value\":" << value
              << ",\"steady_state_error\":" << (setpoint - value)
              << ",\"samples\":[";
    for (size_t i = 0; i < samples.size(); ++i) {
        if (i > 0) std::cout << ",";
        std::cout << samples[i];
    }
    std::cout << "]}" << std::endl;
}

void run_kalman(const std::string& csv) {
    std::vector<double> readings;
    std::stringstream ss(csv);
    std::string tok;
    while (std::getline(ss, tok, ',')) {
        try {
            readings.push_back(std::stod(tok));
        } catch (...) {
        }
    }
    if (readings.empty()) {
        std::cout << "{\"ok\":false,\"error\":\"No valid numeric readings provided\"}" << std::endl;
        return;
    }

    double x = readings[0];
    double p = 1.0;
    double q = 0.04;
    double r = 0.45;
    std::vector<double> filtered;
    filtered.reserve(readings.size());
    for (double z : readings) {
        p = p + q;
        double k = p / (p + r);
        x = x + k * (z - x);
        p = (1.0 - k) * p;
        filtered.push_back(x);
    }

    std::cout << std::fixed << std::setprecision(4);
    std::cout << "{\"ok\":true,\"language\":\"cpp\",\"execution_mode\":\"native_binary\","
              << "\"raw_count\":" << readings.size()
              << ",\"final_estimate\":" << x
              << ",\"variance\":" << p
              << ",\"filtered\":[";
    for (size_t i = 0; i < filtered.size(); ++i) {
        if (i > 0) std::cout << ",";
        std::cout << filtered[i];
    }
    std::cout << "]}" << std::endl;
}

}  // namespace

int main(int argc, char* argv[]) {
    if (argc < 2 || std::string(argv[1]) == "--health") {
        print_health();
        return 0;
    }
    std::string mode = argv[1];
    if (mode == "--ik" && argc >= 6) {
        solve_ik(std::stod(argv[2]), std::stod(argv[3]), std::stod(argv[4]), std::stod(argv[5]));
        return 0;
    }
    if (mode == "--pid" && argc >= 8) {
        run_pid(
            std::stod(argv[2]),
            std::stod(argv[3]),
            std::stod(argv[4]),
            std::stod(argv[5]),
            std::stod(argv[6]),
            std::stoi(argv[7])
        );
        return 0;
    }
    if (mode == "--kalman" && argc >= 3) {
        run_kalman(argv[2]);
        return 0;
    }
    print_health();
    return 0;
}
