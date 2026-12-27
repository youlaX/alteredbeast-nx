// wgsl2glsl in.wgsl entry stage(vert|frag|comp) out.glsl: the GLSL that wgpu-native's own naga writes for one entry point. wgpu's OpenGL
// backend logs it when it makes a pipeline. Used in place of naga-cli, which is not on this PC. The Vulkan-style change of the
// vertex position that the backend asks naga for is taken out again (naga-cli's --keep-coordinate-space).
#include <cstdio>
#include <cstring>
#include <fstream>
#include <regex>
#include <sstream>
#include <string>
#include <webgpu/webgpu.h>
#include <webgpu/wgpu.h>
static std::string g_log[4]; static int g_n = 0; static bool g_verbose = getenv("W2G_LOG") != nullptr;
static WGPUStringView sv(const char *s) { return {s, strlen(s)}; }
int main(int c, char **a) {
    if (c < 5) return 2;
    std::stringstream ss; ss << std::ifstream(a[1], std::ios::binary).rdbuf(); const std::string src = ss.str(), stage = a[3];
    wgpuSetLogCallback([](WGPULogLevel l, WGPUStringView m, void *) {
        std::string s(m.data, m.length);
        if (g_verbose || l <= WGPULogLevel_Error) fprintf(stderr, "%.*s\n", 3000, s.c_str());
        const size_t at = s.find("Naga generated shader:");
        if (at != std::string::npos && g_n < 4) g_log[g_n++] = s.substr(s.find('\n', at) + 1);
    }, nullptr);
    wgpuSetLogLevel(WGPULogLevel_Debug);
    WGPUInstanceExtras ex = {}; ex.chain.sType = (WGPUSType)WGPUSType_InstanceExtras; ex.backends = WGPUInstanceBackend_GL;
    WGPUInstanceDescriptor id = WGPU_INSTANCE_DESCRIPTOR_INIT; id.nextInChain = &ex.chain;
    WGPUInstance in = wgpuCreateInstance(&id);
    WGPUAdapter ad = nullptr; WGPURequestAdapterCallbackInfo ac = WGPU_REQUEST_ADAPTER_CALLBACK_INFO_INIT; ac.mode = WGPUCallbackMode_AllowSpontaneous; ac.userdata1 = &ad;
    ac.callback = [](WGPURequestAdapterStatus, WGPUAdapter x, WGPUStringView m, void *o, void *) { *(WGPUAdapter *)o = x; if (!x) fprintf(stderr, "adapter: %.*s\n", (int)m.length, m.data); };
    wgpuInstanceRequestAdapter(in, nullptr, ac); if (!ad) return 3;
    WGPULimits lim = WGPU_LIMITS_INIT; wgpuAdapterGetLimits(ad, &lim);
    WGPUDeviceDescriptor dd = WGPU_DEVICE_DESCRIPTOR_INIT; dd.requiredLimits = &lim;
    WGPUFeatureName f[1] = {WGPUFeatureName_DualSourceBlending}; dd.requiredFeatures = f; dd.requiredFeatureCount = wgpuAdapterHasFeature(ad, f[0]) ? 1 : 0;
    dd.uncapturedErrorCallbackInfo.callback = [](const WGPUDevice *, WGPUErrorType, WGPUStringView m, void *, void *) { fprintf(stderr, "error: %.*s\n", (int)m.length, m.data); };
    WGPUDevice dev = nullptr; WGPURequestDeviceCallbackInfo dc = WGPU_REQUEST_DEVICE_CALLBACK_INFO_INIT; dc.mode = WGPUCallbackMode_AllowSpontaneous; dc.userdata1 = &dev;
    dc.callback = [](WGPURequestDeviceStatus, WGPUDevice d, WGPUStringView m, void *o, void *) { *(WGPUDevice *)o = d; if (!d) fprintf(stderr, "device: %.*s\n", (int)m.length, m.data); };
    wgpuAdapterRequestDevice(ad, &dd, dc); if (!dev) return 4;
    // a fragment program needs a vertex program with the same outputs, and the other way round
    auto module = [&](const std::string &t) { WGPUShaderSourceWGSL w = WGPU_SHADER_SOURCE_WGSL_INIT; w.code = {t.data(), t.size()}; WGPUShaderModuleDescriptor md = WGPU_SHADER_MODULE_DESCRIPTOR_INIT; md.nextInChain = &w.chain; return wgpuDeviceCreateShaderModule(dev, &md); };
    WGPUShaderModule m = module(src);
    if (stage == "comp") {
        WGPUComputePipelineDescriptor cd = WGPU_COMPUTE_PIPELINE_DESCRIPTOR_INIT; cd.compute.module = m; cd.compute.entryPoint = sv(a[2]);
        wgpuDeviceCreateComputePipeline(dev, &cd);
    } else {
        const char *other = c > 5 ? a[5] : "";
        WGPURenderPipelineDescriptor rd = WGPU_RENDER_PIPELINE_DESCRIPTOR_INIT; rd.vertex.module = m; rd.vertex.entryPoint = sv(stage == "vert" ? a[2] : other);
        rd.primitive.topology = WGPUPrimitiveTopology_TriangleList; rd.multisample.count = 1; rd.multisample.mask = ~0u;
        WGPUFragmentState fs = WGPU_FRAGMENT_STATE_INIT; WGPUColorTargetState t = WGPU_COLOR_TARGET_STATE_INIT; t.format = WGPUTextureFormat_RGBA8Unorm; t.writeMask = WGPUColorWriteMask_All;
        fs.module = m; fs.entryPoint = sv(stage == "frag" ? a[2] : other); fs.targetCount = 1; fs.targets = &t; rd.fragment = &fs;
        WGPUDepthStencilState ds = WGPU_DEPTH_STENCIL_STATE_INIT; ds.format = WGPUTextureFormat_Depth32Float; ds.depthWriteEnabled = WGPUOptionalBool_True; ds.depthCompare = WGPUCompareFunction_Always;
        if (std::string(a[2]) == "hw_load_depth" || std::string(other) == "hw_load_depth") { rd.depthStencil = &ds; t.writeMask = WGPUColorWriteMask_None; }
        wgpuDeviceCreateRenderPipeline(dev, &rd);
    }
    std::string out;
    for (int i = 0; i < g_n; ++i) {
        const bool vs = g_log[i].find("gl_Position") != std::string::npos && g_log[i].find("gl_FragCoord") == std::string::npos;
        if (stage == "comp" || vs == (stage == "vert")) { out = g_log[i]; break; }
    }
    if (out.empty()) { fprintf(stderr, "no program for %s (%d logged)\n", a[2], g_n); return 5; }
    out = std::regex_replace(out, std::regex("[ \t]*gl_Position\\.yz = vec2\\([^\n]*\n"), "");
    out = std::regex_replace(out, std::regex("[ \t]*gl_PointSize = 1\\.0;\n"), "");
    std::ofstream(a[4], std::ios::binary) << out;
    fflush(nullptr); _Exit(0);
}
