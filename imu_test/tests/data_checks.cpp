#include "../imu_data.h"

static_assert(motionIdentitySupported(0x71), "MPU-9250 identity");
static_assert(motionIdentitySupported(0x70), "MPU-6500 diagnostic compatibility");
static_assert(motionIdentitySupported(0x73), "MPU-9255 diagnostic compatibility");
static_assert(!motionIdentitySupported(0x68), "I2C address is not a device identity");
static_assert(!motionIdentitySupported(0), "Do not configure unknown devices");
static_assert(bigEndian(0x40, 0x00) == 16384, "MPU byte order");
static_assert(bigEndian(0xff, 0x7d) == -131, "MPU negative reading");
static_assert(bigEndian(0x80, 0x00) == -32768, "Minimum signed reading");
static_assert(littleEndian(0x7d, 0xff) == -131, "AK8963 byte order");
static_assert(littleEndian(0xff, 0x7f) == 32767, "Maximum signed reading");
static_assert(accelerationG(16384) == 1.0f, "Acceleration scale");
static_assert(accelerationG(-16384) == -1.0f, "Acceleration sign");
static_assert(rotationDps(131) == 1.0f, "Gyroscope scale");
static_assert(rotationDps(-131) == -1.0f, "Gyroscope sign");
static_assert(magneticUt(100, 128) > 14.99f && magneticUt(100, 128) < 15.01f,
              "16-bit magnetometer scale");
static_assert(magneticUt(-100, 128) < -14.99f, "Magnetometer sign");
static_assert(magneticUt(100, 192) > 18.74f && magneticUt(100, 192) < 18.76f,
              "Factory sensitivity adjustment");
static_assert(magneticUt(100, 0) > 7.49f && magneticUt(100, 0) < 7.51f,
              "Factory adjustment byte lower boundary");
static_assert(magneticUt(100, 255) > 22.44f && magneticUt(100, 255) < 22.45f,
              "Factory adjustment byte upper boundary");
static_assert(!sampleFresh(true, 0, 0, 0, 1000), "No sample is not zero data");
static_assert(!sampleFresh(false, 1, 100, 100, 1000), "Failed reads are invalid");
static_assert(sampleFresh(true, 1, 100, 1100, 1000), "Fresh boundary");
static_assert(!sampleFresh(true, 1, 100, 1101, 1000), "Stale boundary");
static_assert(sampleFresh(true, 1, 0xfffffff0, 0x10, 1000), "Millis wrap");
