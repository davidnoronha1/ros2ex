#include "counter.hpp"

namespace counter_cpp
{

Counter::Counter(std::int64_t limit)
: limit_(limit > 0 ? limit : 1)
{
}

std::int64_t Counter::next()
{
  const std::int64_t out = value_;
  value_ = (value_ + 1) % limit_;
  return out;
}

}  // namespace counter_cpp
