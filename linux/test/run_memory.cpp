// run_memory <root> <in.rgba8> <width> <height>
//
// The ways one network's memory serves several runtimes, each compared byte for byte with a runtime that was built
// alone. On RDNA3 the arenas have FP16 twins, and every one of these paths has to hand over, zero or make again both
// (nr_graph.cpp use_twins, make_act, retarget; nr_runtime.cpp reload_network): a path that forgets the twin still runs
// and gives a wrong picture.
//   share     a runtime at another source extent of the same working extent (Runtime::share_for)
//   plan      a plan of another working extent in the same memory, and back (Runtime::plan, with_slot_of: retarget)
//   own arena a second activation arena for the same weights (RuntimeConfig::own_act)
//   arena     another network in this one's activation arena, and back (RuntimeConfig::act_arena)
//   offload   the weights to RAM and back (offload_network, reload_network)
// <root> holds dlssnr-amd/ with CC_SMALL_FP8.bin and CC_SILVER_AARDWOLD.bin (the installed layout).
#include "nr_runtime.hpp"
#include "nrvk.hpp"
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <memory>

int main(int argc, char** argv) try {
    if (argc != 5) { std::fprintf(stderr, "usage: run_memory <root> <in.rgba8> <w> <h>\n"); return 2; }
    const uint32_t W = uint32_t(atoi(argv[3])), H = uint32_t(atoi(argv[4]));
    std::ifstream file(argv[2], std::ios::binary);
    const std::vector<uint8_t> input((std::istreambuf_iterator<char>(file)), {});
    if (input.size() != size_t(W) * H * 4) { std::fprintf(stderr, "input is not %ux%u RGBA8\n", W, H); return 2; }
    nrvk::Context ctx;
    ctx.create();
    nr::HostDevice host;
    host.instance = ctx.instance; host.physical = ctx.physical; host.device = ctx.device;
    host.queue = ctx.queue; host.queue_family = ctx.family;

    constexpr int kSmall = 1, kSilver = 0;   // RuntimeConfig::network
    auto config = [&](int network, uint32_t w, uint32_t h) {
        nr::RuntimeConfig c;
        c.root = argv[1]; c.width = w; c.height = h; c.colour_format = VK_FORMAT_R8G8B8A8_UNORM; c.network = network;
        c.capacity = 1.0;
        return c;
    };
    auto make = [&](const nr::RuntimeConfig& c) { return std::make_unique<nr::Runtime>(host, c); };
    auto frame = [&](nr::Runtime& r, uint32_t w, uint32_t h) {   // the input's top left w x h through the network
        std::vector<uint8_t> px(size_t(w) * h * 4);
        for (uint32_t y = 0; y < h; ++y) std::memcpy(&px[size_t(y) * w * 4], &input[size_t(y) * W * 4], size_t(w) * 4);
        auto image = ctx.image(w, h, VK_FORMAT_R8G8B8A8_UNORM, false, true, true);
        ctx.upload(image, px.data(), px.size());
        nr::ColourFrame f;
        f.image = image.handle; f.format = VK_FORMAT_R8G8B8A8_UNORM; f.width = w; f.height = h;
        f.before = f.after = image.layout;
        f.usage = VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT;
        nr::RecordResult result{};
        ctx.one_shot([&](VkCommandBuffer cmd) { result = r.record(cmd, f, nr::Controls{}); });
        if (!result.applied) throw std::runtime_error("the network was not applied");
        ctx.download(image, px.data(), px.size());
        ctx.destroy(image);
        return px;
    };
    int failed = 0;
    auto expect = [&](const char* what, const std::vector<uint8_t>& got, const std::vector<uint8_t>& want) {
        size_t n = 0;
        for (size_t i = 0; i < want.size(); ++i) n += got[i] != want[i];
        std::printf("memory: %-44s %s", what, n ? "FAIL" : "identical\n");
        if (n) { std::printf(" (%zu of %zu bytes differ)\n", n, want.size()); ++failed; }
    };

    const uint32_t w2 = W - 2, h2 = H - 2, w3 = W * 5 / 6 / 8 * 8, h3 = H * 5 / 6 / 8 * 8;
    const auto full = frame(*make(config(kSmall, W, H)), W, H);
    const auto near = frame(*make(config(kSmall, w2, h2)), w2, h2);
    const auto lower = frame(*make(config(kSmall, w3, h3)), w3, h3);
    const auto silver = frame(*make(config(kSilver, W, H)), W, H);

    auto c = config(kSmall, W, H);
    c.act_slack = 2.0;   // room for the other network
    auto a = make(c);
    expect("the network that lends its memory", frame(*a, W, H), full);

    auto cs = config(kSmall, w2, h2);
    cs.share = a->share_for(w2, h2);
    if (!cs.share) throw std::runtime_error("the second extent has another working extent: choose another frame");
    auto s = make(cs);
    if (s->network_id() != a->network_id()) throw std::runtime_error("share: a network of its own was built");
    expect("share: another source extent", frame(*s, w2, h2), near);
    expect("share: the first runtime again", frame(*a, W, H), full);

    auto cp = config(kSmall, w3, h3);
    cp.plan_only = true;
    auto planned = make(cp)->plan();
    cp.plan_only = false;
    cp.share = a->with_slot_of(planned);
    if (!cp.share) throw std::runtime_error("plan: it does not fit the network's memory");
    auto p = make(cp);
    if (p->network_id() != a->network_id()) throw std::runtime_error("plan: a network of its own was built");
    expect("plan: another working extent", frame(*p, w3, h3), lower);
    expect("plan: the first runtime again", frame(*a, W, H), full);

    auto co = config(kSmall, W, H);
    co.share = a->share_for(W, H); co.own_act = true;
    auto o = make(co);
    if (o->act_id() == a->act_id()) throw std::runtime_error("own arena: the network's arena was taken");
    expect("own arena: the same weights", frame(*o, W, H), full);
    expect("own arena: the first runtime again", frame(*a, W, H), full);

    auto cn = config(kSilver, W, H);
    cn.act_arena = a->act_arena();
    auto n = make(cn);
    if (n->act_id() != a->act_id()) throw std::runtime_error("arena: the other network made an arena of its own");
    expect("arena: another network in it", frame(*n, W, H), silver);
    expect("arena: the first runtime again", frame(*a, W, H), full);
    expect("arena: and the other network again", frame(*n, W, H), silver);

    auto core = a->share_for(W, H);
    s.reset(); p.reset(); o.reset(); n.reset(); cn.act_arena.reset(); a.reset();
    if (!nr::offload_network(host, *core)) throw std::runtime_error("offload_network failed");
    if (!nr::reload_network(host, *core, nullptr, 1.0)) throw std::runtime_error("reload_network failed");
    auto cr = config(kSmall, W, H);
    cr.share = core;
    auto r = make(cr);
    if (r->network_id() != nr::core_network(*core)) throw std::runtime_error("offload: a network of its own was built");
    expect("offload: the weights to RAM and back", frame(*r, W, H), full);
    std::printf("memory: %s\n", failed ? "FAIL" : "ok");
    return failed ? 1 : 0;
} catch (const std::exception& error) {
    std::fprintf(stderr, "error: %s\n", error.what());
    return 1;
}
