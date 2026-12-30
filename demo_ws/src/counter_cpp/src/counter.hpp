#pragma once

#include <cstdint>

namespace counter_cpp
{

// Wrapping counter: counts 0..limit-1 and then starts again from 0.
class Counter
{
public:
  explicit Counter(std::int64_t limit);
  std::int64_t next();

private:
  std::int64_t limit_;
  std::int64_t value_{0};
};

}  // namespace counter_cpp
