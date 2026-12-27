#pragma once

// The deko3d layer under the WebGPU shim (wgpu_deko.cpp): a device, a queue, memory the CPU writes and the GPU reads, images, and the
// swap chain on the console's own window. Nothing of the WebGPU object model here — that file has enough of its own.
//
// Every buffer and image is a deko3d memory block, page-aligned, with the CPU-uncached/Gpu-cached flags the console wants for memory both
// sides touch. The GPU's L2 is not coherent with the CPU, so anything written by the CPU must be followed by flush() before the GPU reads
// it, and anything written by the GPU must be followed by invalidate() before the CPU reads it (both are the barriers NETHerSX2 uses:
// DkBarrier_Full with DkInvalidateFlags_L2Cache).

#include <cstdint>
#include <deko3d.hpp>
#include <memory>
#include <vector>

namespace ps2::gs::gpu::deko {

// The image formats gpu.cpp asks for. (Colour and depth targets, R32F for the depth upload, RGBA8Uint for the frame the compute
// renderer keeps, RGBA8Unorm for the display.)
// For the log: time the CPU spent waiting for the GPU, how often it waited, and how many readbacks were asked for.
inline std::uint64_t g_wait_us = 0, g_wait_count = 0, g_read_count = 0;

enum class Format { Rgba8Unorm, Rgba8Uint, R32Float, Depth32Float, Depth16Unorm };

// The deko3d format of one of those, or DkImageFormat_None for a format this layer does not know.
DkImageFormat image_format(Format format);

// A page-aligned memory block: the CPU address, the GPU address and the size, for the same bytes.
// A block whose last owner let go: destroyed only after the GPU has finished every submission that may use it.
void retire(dk::UniqueMemBlock &&block);

struct Memory {
    ~Memory() {
        if (block) retire(static_cast<dk::UniqueMemBlock &&>(block));
    }
    dk::UniqueMemBlock block;
    std::uint8_t *cpu = nullptr;
    DkGpuAddr gpu = 0;
    std::uint32_t size = 0;
};

// A memory block that is a texture: one image, one view of it (what a render pass or a descriptor wants).
struct Image {
    std::shared_ptr<Memory> memory;
    dk::Image image;
    DkImageView view{};
    Format format = Format::Rgba8Unorm;
    std::uint32_t width = 0, height = 0;
    // Its two entries in the device's descriptor tables, made on first use: one for reading it as a texture (a handle and a sampler),
    // one for writing it as a storage image. They belong to the image and not to the WebGPU texture object, because gpu.cpp makes a new
    // texture object for the same screen image every frame and the table has a thousand entries.
    std::uint32_t image_slot = 0xFFFFFFFFu, storage_slot = 0xFFFFFFFFu;
};

// The device, the queue and the command list a frame is recorded into. One Gpu per program.
class Gpu {
public:
    ~Gpu();
    bool open(std::uint32_t command_bytes = 4 << 20);  // the frame's list also records one copy per queue write
    void close();

    dk::Device device() const { return m_device; }
    dk::Queue queue() const { return m_queue; }
    bool is_open() const { return static_cast<bool>(m_device); }

    // flags: DkMemBlockFlags_CpuUncached | DkMemBlockFlags_GpuCached for what both sides touch, plus DkMemBlockFlags_Code for shaders.
    std::shared_ptr<Memory> allocate(std::uint64_t bytes, std::uint32_t flags);
    // A texture: DkImageFlags_UsageRender | UsageStorage | UsageSample | UsageTransfer as needed by the caller.
    std::shared_ptr<Image> image(std::uint32_t width, std::uint32_t height, Format format, std::uint32_t flags);

    // How many submissions may be on their way at once (PS2_DEKO_FLIGHT, 1 or 2; 2 unless set). With two, a long list and the short one after it
    // overlap the recording of the next: the drawing thread used to stand still 7 to 9 ms a refresh wherever this game got busy.
    // Whoever keeps something for the GPU keeps kFlight + 1 of it: one being written, the others perhaps still read.
    static constexpr unsigned kFlight = 2;
    static unsigned flight();
    // Recording. begin() waits for the submission `flight()` before this one, so its command memory is free again; it starts with a barrier, and
    // the L2 invalidate that makes what the CPU wrote since visible to the GPU.
    DkCmdBuf begin();
    // Submit what begin() recorded, and optionally wait for the GPU to finish it.
    void submit(bool wait);
    void wait();  // for everything sent so far
    bool in_error() const;

    // Call after the CPU has written a buffer the GPU will read (a queue write): the next begin() starts with the invalidate.
    void note_cpu_write();
    // Make what the GPU wrote readable by the CPU: a barrier and a wait. Reading without this can see the L2's stale lines instead.
    void sync_for_cpu_read();

private:
    dk::UniqueDevice m_device;
    dk::UniqueQueue m_queue;
    struct Sent {
        dk::UniqueMemBlock memory;
        dk::UniqueCmdBuf commands;
        DkFence fence{};
        bool pending = false;
        std::vector<dk::UniqueMemBlock> dead;  // let go before this submission was sent: it may still use them
    };
    void finish(Sent &sent);
    Sent m_sent[kFlight];
    unsigned m_at = 0;  // the one to record into next: the oldest
    bool m_cpu_wrote = false;
    std::uint32_t m_command_bytes = 0;
};

// The console's window and the three images the compositor presents from: acquired (one at a time), cleared or drawn into, presented.
class Swapchain {
public:
    // `window` is the console's NWindow (nwindowGetDefault()).
    bool create(Gpu &gpu, void *window, std::uint32_t width, std::uint32_t height);
    void destroy();
    bool ok() const { return static_cast<bool>(m_swapchain); }

    // Blocks until a back buffer is free. nullptr when the swap chain is not usable (the caller then draws nowhere).
    std::shared_ptr<Image> acquire();
    void present();
    std::shared_ptr<Image> current() const { return m_slot < 0 ? nullptr : m_images[m_slot]; }
    std::uint32_t width() const { return m_width; }
    std::uint32_t height() const { return m_height; }

private:
    dk::UniqueSwapchain m_swapchain;
    Gpu *m_gpu = nullptr;
    std::shared_ptr<Image> m_images[3];
    int m_slot = -1;
    std::uint32_t m_width = 0, m_height = 0;
};

}
