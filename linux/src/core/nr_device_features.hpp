#pragma once
#ifndef NR_ARCH_RDNA3
#define NR_ARCH_RDNA3 0
#endif
#include <vulkan/vulkan.h>
#include <vulkan/vk_layer.h>
#include <cstddef>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>
#include "nr_device_chain_sizes.hpp"

namespace nr {
// Own only the additions and the prefix that needs editing. The remainder, including
// structures introduced after our headers, belongs to the caller until vkCreateDevice returns.
class Int4Device {
    using Binary = VkPhysicalDevicePipelineBinaryFeaturesKHR;
    using Maintenance = VkPhysicalDeviceMaintenance5FeaturesKHR;
    using Core14 = VkPhysicalDeviceVulkan14Features;
    using Node = std::unique_ptr<void, decltype(&std::free)>;
    static constexpr auto binary_type = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PIPELINE_BINARY_FEATURES_KHR;
    static constexpr auto maintenance_type = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAINTENANCE_5_FEATURES_KHR;
    static constexpr auto core14_type = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_4_FEATURES;
    Binary binary{binary_type, nullptr, VK_TRUE};
    Maintenance maintenance{maintenance_type, nullptr, VK_TRUE};
    std::vector<Node> copies;
    std::vector<const char*> names;

    // Read only the common header until the type is known. Use byte copies for
    // differently typed nodes even when the compiler inlines the entire walk.
    static VkBaseInStructure header(const void* p) {
        VkBaseInStructure h;
        std::memcpy(&h, p, sizeof h);
        return h;
    }
    static bool needs_enable(VkStructureType t, const void* p) {
        switch (t) {
        case binary_type: return !static_cast<const Binary*>(p)->pipelineBinaries;
        case maintenance_type: return !static_cast<const Maintenance*>(p)->maintenance5;
        case core14_type: return !static_cast<const Core14*>(p)->maintenance5;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES:
            return !static_cast<const VkPhysicalDeviceVulkan11Features*>(p)->storageBuffer16BitAccess;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_16BIT_STORAGE_FEATURES:
            return !static_cast<const VkPhysicalDevice16BitStorageFeatures*>(p)->storageBuffer16BitAccess;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES: {
            const auto* f = static_cast<const VkPhysicalDeviceVulkan12Features*>(p);
            return !f->storageBuffer8BitAccess || !f->shaderFloat16 || !f->shaderInt8 || !f->vulkanMemoryModel;
        }
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_8BIT_STORAGE_FEATURES:
            return !static_cast<const VkPhysicalDevice8BitStorageFeatures*>(p)->storageBuffer8BitAccess;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES: {
            const auto* f = static_cast<const VkPhysicalDeviceShaderFloat16Int8Features*>(p);
            return !f->shaderFloat16 || !f->shaderInt8;
        }
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_MEMORY_MODEL_FEATURES:
            return !static_cast<const VkPhysicalDeviceVulkanMemoryModelFeatures*>(p)->vulkanMemoryModel;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES:
            return !static_cast<const VkPhysicalDeviceVulkan13Features*>(p)->subgroupSizeControl;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SUBGROUP_SIZE_CONTROL_FEATURES:
            return !static_cast<const VkPhysicalDeviceSubgroupSizeControlFeatures*>(p)->subgroupSizeControl;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_COOPERATIVE_MATRIX_FEATURES_KHR:
            return !static_cast<const VkPhysicalDeviceCooperativeMatrixFeaturesKHR*>(p)->cooperativeMatrix;
#if !NR_ARCH_RDNA3
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT8_FEATURES_EXT: {
            const auto* f = static_cast<const VkPhysicalDeviceShaderFloat8FeaturesEXT*>(p);
            return !f->shaderFloat8 || !f->shaderFloat8CooperativeMatrix;
        }
#endif
        default: return false;
        }
    }
    static void enable_fields(VkStructureType t, void* p) {
        switch (t) {
        case binary_type: static_cast<Binary*>(p)->pipelineBinaries = VK_TRUE; break;
        case maintenance_type: static_cast<Maintenance*>(p)->maintenance5 = VK_TRUE; break;
        case core14_type: static_cast<Core14*>(p)->maintenance5 = VK_TRUE; break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES:
            static_cast<VkPhysicalDeviceVulkan11Features*>(p)->storageBuffer16BitAccess = VK_TRUE; break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_16BIT_STORAGE_FEATURES:
            static_cast<VkPhysicalDevice16BitStorageFeatures*>(p)->storageBuffer16BitAccess = VK_TRUE; break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES: {
            auto* f = static_cast<VkPhysicalDeviceVulkan12Features*>(p);
            f->storageBuffer8BitAccess = f->shaderFloat16 = f->shaderInt8 = f->vulkanMemoryModel = VK_TRUE;
            break;
        }
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_8BIT_STORAGE_FEATURES:
            static_cast<VkPhysicalDevice8BitStorageFeatures*>(p)->storageBuffer8BitAccess = VK_TRUE; break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES: {
            auto* f = static_cast<VkPhysicalDeviceShaderFloat16Int8Features*>(p);
            f->shaderFloat16 = f->shaderInt8 = VK_TRUE;
            break;
        }
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_MEMORY_MODEL_FEATURES:
            static_cast<VkPhysicalDeviceVulkanMemoryModelFeatures*>(p)->vulkanMemoryModel = VK_TRUE; break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES:
            static_cast<VkPhysicalDeviceVulkan13Features*>(p)->subgroupSizeControl = VK_TRUE; break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SUBGROUP_SIZE_CONTROL_FEATURES:
            static_cast<VkPhysicalDeviceSubgroupSizeControlFeatures*>(p)->subgroupSizeControl = VK_TRUE; break;
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_COOPERATIVE_MATRIX_FEATURES_KHR:
            static_cast<VkPhysicalDeviceCooperativeMatrixFeaturesKHR*>(p)->cooperativeMatrix = VK_TRUE; break;
#if !NR_ARCH_RDNA3
        case VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT8_FEATURES_EXT: {
            auto* f = static_cast<VkPhysicalDeviceShaderFloat8FeaturesEXT*>(p);
            f->shaderFloat8 = f->shaderFloat8CooperativeMatrix = VK_TRUE;
            break;
        }
#endif
        default: break;
        }
    }
    void add_feature(VkStructureType type) {
        const size_t size = nr_device_chain_size(type);
        if (!size) throw std::runtime_error("unknown device feature sType " + std::to_string(type));
        Node node(std::calloc(1, size), std::free);
        if (!node) throw std::bad_alloc();
        auto* feature = static_cast<VkBaseOutStructure*>(node.get());
        feature->sType = type;
        feature->pNext = static_cast<VkBaseOutStructure*>(const_cast<void*>(info.pNext));
        enable_fields(type, feature);
        copies.push_back(std::move(node));
        info.pNext = feature;
    }
    void copy_through(const void* last) {
        unsigned char* prev = nullptr;
        for (auto p = info.pNext; p; ) {
            const auto h = header(p);
            const size_t size = nr_device_chain_size(h.sType);
            if (!size) throw std::runtime_error("unknown device pNext sType " + std::to_string(h.sType));
            Node node(std::malloc(size), std::free);
            if (!node) throw std::bad_alloc();
            auto* bytes = static_cast<unsigned char*>(node.get());
            copies.push_back(std::move(node));
            std::memcpy(bytes, p, size);
            enable_fields(h.sType, bytes);
            if (prev) {
                const void* link = bytes;
                std::memcpy(prev + offsetof(VkBaseInStructure, pNext), &link, sizeof link);
            } else info.pNext = bytes;
            if (p == last) break;   // keep the original successor
            prev = bytes;
            p = h.pNext;
        }
    }
    void enable_features() {
        bool have_binary = false, have_maintenance = false;
        bool have_core11 = false, have_storage16 = false;
        bool have_core12 = false, have_storage8 = false, have_float16int8 = false, have_memory_model = false;
        bool have_core13 = false, have_subgroup = false, have_cooperative_matrix = false;
#if !NR_ARCH_RDNA3
        bool have_float8 = false;
#endif
        const void* last = nullptr;
        auto slow = info.pNext;
        bool advance = false;
        for (auto p = info.pNext; p; ) {
            const auto h = header(p);
            have_binary |= h.sType == binary_type;
            have_maintenance |= h.sType == maintenance_type || h.sType == core14_type;
            have_core11 |= h.sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES;
            have_storage16 |= h.sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_16BIT_STORAGE_FEATURES;
            have_core12 |= h.sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES;
            have_storage8 |= h.sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_8BIT_STORAGE_FEATURES;
            have_float16int8 |= h.sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES;
            have_memory_model |= h.sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_MEMORY_MODEL_FEATURES;
            have_core13 |= h.sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES;
            have_subgroup |= h.sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SUBGROUP_SIZE_CONTROL_FEATURES;
            have_cooperative_matrix |= h.sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_COOPERATIVE_MATRIX_FEATURES_KHR;
#if !NR_ARCH_RDNA3
            have_float8 |= h.sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT8_FEATURES_EXT;
#endif
            if (needs_enable(h.sType, p)) last = p;
            p = h.pNext;
            if (advance) slow = header(slow).pNext;
            advance = !advance;
            if (p && p == slow) throw std::runtime_error("cyclic device pNext");
        }
        if (last) copy_through(last);
        if (!have_core11 && !have_storage16)
            add_feature(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_16BIT_STORAGE_FEATURES);
        if (!have_core12) {
            if (!have_storage8) add_feature(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_8BIT_STORAGE_FEATURES);
            if (!have_float16int8) add_feature(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES);
            if (!have_memory_model) add_feature(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_MEMORY_MODEL_FEATURES);
        }
        if (!have_core13 && !have_subgroup)
            add_feature(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SUBGROUP_SIZE_CONTROL_FEATURES);
        if (!have_cooperative_matrix)
            add_feature(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_COOPERATIVE_MATRIX_FEATURES_KHR);
#if !NR_ARCH_RDNA3
        if (!have_float8)
            add_feature(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT8_FEATURES_EXT);
#endif
        // pNext on feature structs is void* even on the read-only device input chain.
        if (!have_maintenance) {
            maintenance.pNext = const_cast<void*>(info.pNext);
            info.pNext = &maintenance;
        }
        if (!have_binary) {
            binary.pNext = const_cast<void*>(info.pNext);
            info.pNext = &binary;
        }
    }
    void add_extension(const char* name) {
        for (const char* n : names) if (!std::strcmp(n, name)) return;
        names.push_back(name);
    }
public:
    VkDeviceCreateInfo info;
    Int4Device(const Int4Device&) = delete;
    Int4Device& operator=(const Int4Device&) = delete;
    Int4Device(VkPhysicalDevice phys, const VkDeviceCreateInfo& ci,
               PFN_vkEnumerateDeviceExtensionProperties enumerate, PFN_vkGetPhysicalDeviceFeatures2 query) : info(ci) {
        if (!enumerate || !query) throw std::runtime_error("Vulkan device feature queries unavailable");
        uint32_t count = 0;
        auto check = [](VkResult r) {
            if (r != VK_SUCCESS) throw std::runtime_error("vkEnumerateDeviceExtensionProperties returned " + std::to_string(r));
        };
        check(enumerate(phys, nullptr, &count, nullptr));
        std::vector<VkExtensionProperties> have(count);
        if (count) check(enumerate(phys, nullptr, &count, have.data()));
        for (const auto name : {VK_KHR_PIPELINE_BINARY_EXTENSION_NAME, VK_KHR_MAINTENANCE_5_EXTENSION_NAME}) {
            bool offered = false;
            for (uint32_t i = 0; i < count; ++i) offered |= !std::strcmp(have[i].extensionName, name);
            if (!offered) throw std::runtime_error(std::string(name) + " was not listed by Vulkan");
        }
        Maintenance m5{maintenance_type};
        Binary pb{binary_type, &m5};
        VkPhysicalDeviceFeatures2 f2{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2, &pb};
        query(phys, &f2);
        if (!pb.pipelineBinaries) throw std::runtime_error("Vulkan reported pipelineBinaries = 0");
        if (!m5.maintenance5) throw std::runtime_error("Vulkan reported maintenance5 = 0");
        enable_features();
        for (uint32_t i = 0; i < ci.enabledExtensionCount; ++i) names.push_back(ci.ppEnabledExtensionNames[i]);
        add_extension(VK_KHR_PIPELINE_BINARY_EXTENSION_NAME);
        add_extension(VK_KHR_MAINTENANCE_5_EXTENSION_NAME);
        if (names.size() != ci.enabledExtensionCount) {
            info.enabledExtensionCount = uint32_t(names.size());
            info.ppEnabledExtensionNames = names.data();
        }
    }
};
} // namespace nr
