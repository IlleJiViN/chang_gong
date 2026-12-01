#pragma once

#include <stdint.h>

struct SensorState {
  const char *status = "not_initialized";
  int identity = -1;
  bool initialized = false;
  bool valid = false;
  uint32_t samples = 0;
  uint32_t sampleMs = 0;
};

constexpr bool motionIdentitySupported(int identity) {
  return identity == 0x71 || identity == 0x73 || identity == 0x70;
}

inline const char *motionModel(int identity) {
  switch (identity) {
    case 0x71: return "MPU-9250";
    case 0x73: return "MPU-9255";
    case 0x70: return "MPU-6500";
    default: return "unidentified";
  }
}

// MPU motion registers are big-endian; AK8963 magnetic registers are little-endian.
constexpr int16_t signedWord(uint16_t word) {
  return word < 0x8000 ? int16_t(word) : int16_t(int32_t(word) - 65536);
}

constexpr int16_t bigEndian(uint8_t high, uint8_t low) {
  return signedWord((uint16_t(high) << 8) | low);
}

constexpr int16_t littleEndian(uint8_t low, uint8_t high) {
  return bigEndian(high, low);
}

constexpr float accelerationG(int16_t raw) {
  return raw / 16384.0f;  // ACCEL_FS_SEL=0: +/-2 g.
}

constexpr float rotationDps(int16_t raw) {
  return raw / 131.0f;  // GYRO_FS_SEL=0: +/-250 degrees/second.
}

constexpr float magneticUt(int16_t raw, uint8_t adjustment) {
  // 16-bit AK8963 output, including the factory Fuse ROM sensitivity adjustment.
  return raw * 0.15f * (1.0f + (int(adjustment) - 128) / 256.0f);
}

constexpr bool sampleFresh(bool valid, uint32_t samples, uint32_t sampleMs,
                           uint32_t now, uint32_t maxAgeMs) {
  return valid && samples != 0 && uint32_t(now - sampleMs) <= maxAgeMs;
}
