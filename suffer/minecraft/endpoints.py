"""All remote endpoints in one place (overridable for tests / mirrors)."""
from dataclasses import dataclass


@dataclass
class Endpoints:
    version_manifest: str = "https://launchermeta.mojang.com/mc/game/version_manifest_v2.json"
    resources: str = "https://resources.download.minecraft.net"
    libraries: str = "https://libraries.minecraft.net"
    java_runtime_index: str = ("https://launchermeta.mojang.com/v1/products/java-runtime/"
                               "2ec0cc96c44e5a76b9c8b7c39df7210883d12871/all.json")
    fabric_meta: str = "https://meta.fabricmc.net/v2"
    quilt_meta: str = "https://meta.quiltmc.org/v3"
    forge_promotions: str = "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json"
    forge_maven: str = "https://maven.minecraftforge.net"
    neoforge_maven: str = "https://maven.neoforged.net/releases"


DEFAULT = Endpoints()
