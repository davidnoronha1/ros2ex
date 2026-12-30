#include <chrono>
#include <memory>

#include "rclcpp/rclcpp.hpp"
#include "std_msgs/msg/int64.hpp"

#include "counter.hpp"

using namespace std::chrono_literals;

class CounterNode : public rclcpp::Node
{
public:
  CounterNode()
  : Node("counter_node"),
    counter_(declare_parameter<std::int64_t>("limit", 100))
  {
    pub_ = create_publisher<std_msgs::msg::Int64>("count", 10);
    timer_ = create_wall_timer(1s, [this]() {
        std_msgs::msg::Int64 msg;
        msg.data = counter_.next();
        RCLCPP_INFO(get_logger(), "count: %ld", static_cast<long>(msg.data));
        pub_->publish(msg);
      });
  }

private:
  counter_cpp::Counter counter_;
  rclcpp::Publisher<std_msgs::msg::Int64>::SharedPtr pub_;
  rclcpp::TimerBase::SharedPtr timer_;
};

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<CounterNode>());
  rclcpp::shutdown();
  return 0;
}
