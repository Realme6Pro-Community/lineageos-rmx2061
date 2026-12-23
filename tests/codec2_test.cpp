// SPDX-License-Identifier: Apache-2.0
// Test the two entry points without loading any vendor libraries.
#include <cassert>
#include <cstring>
#include <initializer_list>
#include <memory>

enum Stage { Factory, Init, Register, Join };
static Stage failAt, reached;
static bool started;
constexpr int C2_OK = 0;
struct C2ComponentStore {};
#define ALOGE(...)

namespace android {
constexpr int OK = 0;
struct ProcessState {
    static ProcessState* initWithDriver(const char* driver) {
#ifdef DOLBY_VISION_STORE
        assert(!strcmp(driver, "/dev/hwbinder"));
#else
        assert(!strcmp(driver, "/dev/vndbinder"));
#endif
        static ProcessState process;
        return &process;
    }
    void startThreadPool() { started = true; }
};
template<class T> struct sp {
    static auto make(const std::shared_ptr<C2ComponentStore>& store) {
        assert(store);
        return std::make_shared<T>();
    }
};
std::shared_ptr<C2ComponentStore> GetCodec2DolbyComponentStore() {
    reached = Factory;
    return failAt == Factory ? nullptr : std::make_shared<C2ComponentStore>();
}
namespace hardware {
void configureRpcThreadpool(int threads, bool join) { assert(started && threads > 0 && join); }
void joinRpcThreadpool() { reached = Join; }
namespace media::c2::V1_0::utils {
struct ComponentStore {
    int status() { reached = Init; return failAt == Init ? -1 : C2_OK; }
    int registerAsService(const char* instance) {
#ifdef DOLBY_VISION_STORE
        assert(!strcmp(instance, "dolby"));
#else
        assert(!strcmp(instance, "default1"));
#endif
        reached = Register;
        return failAt == Register ? -1 : OK;
    }
};
}
}
}

#define main launch
#include "Codec2Service.cpp"
#undef main

int main() {
    for (Stage stage : {Factory, Init, Register, Join}) {
        started = false;
        failAt = stage;
        // A real join never returns. Unexpected return must fail the service.
        assert(launch() == EXIT_FAILURE && started && reached == stage);
    }
}
