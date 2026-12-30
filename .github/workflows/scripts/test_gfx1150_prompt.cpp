#include "strata/core/arch_defaults.hpp"

#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace strata::core {
bool igpu_prompt_set_enabled(const char*, bool, bool);
std::vector<std::pair<std::string, std::string>> igpu_default_env(const char*, bool, bool, bool);
}

int main() {
    using namespace strata::core;
    unsetenv("STRATA_IGPU_PROMPT_SET");
    unsetenv("STRATA_IGPU_DEFAULTS");
    if (!igpu_prompt_set_enabled("gfx1150", false, false) ||
        !igpu_prompt_set_enabled("gfx1150:sramecc-:xnack-", false, false) ||
        igpu_prompt_set_enabled("gfx1151", false, false) ||
        igpu_default_env("gfx1150", true, false, false).empty() ||
        !igpu_default_env("gfx1150", false, false, false).empty()) return 1;
    setenv("STRATA_IGPU_PROMPT_SET", "0", 1);
    if (igpu_prompt_set_enabled("gfx1150", false, false) ||
        !igpu_default_env("gfx1150", true, false, false).empty()) return 2;
    unsetenv("STRATA_IGPU_PROMPT_SET");
    setenv("STRATA_IGPU_DEFAULTS", "0", 1);
    if (igpu_prompt_set_enabled("gfx1150", false, false)) return 3;
    unsetenv("STRATA_IGPU_DEFAULTS");
    setenv("STRATA_HIP_WMMA", "0", 1);
    unsetenv("STRATA_PF_GEMM");
    apply_arch_defaults("gfx1150", true);
    const char* wmma = std::getenv("STRATA_HIP_WMMA");
    const char* gemm = std::getenv("STRATA_PF_GEMM");
    if (!wmma || std::strcmp(wmma, "0") != 0 || !gemm || std::strcmp(gemm, "1") != 0) return 4;
    return 0;
}
