#!/usr/bin/env python3
import json
import os
import subprocess
import sys


BENCHMARKS = "docs/performance/rdna3.json"
RESOLUTIONS = ("1080p", "1440p", "4K")


def output(command):
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"command failed: {' '.join(command)}")
    return result.stdout


def previous_release_tag(repo, current_tag):
    releases = json.loads(
        output(["gh", "release", "list", "--repo", repo, "--limit", "1000",
                "--json", "tagName,publishedAt"])
    )
    existing = next((release for release in releases if release["tagName"] == current_tag), None)
    if existing:
        candidates = [
            release for release in releases
            if release["tagName"] != current_tag and release["publishedAt"] < existing["publishedAt"]
        ]
    else:
        candidates = [release for release in releases if release["tagName"] != current_tag]

    if candidates:
        return max(candidates, key=lambda release: release["publishedAt"])["tagName"]

    upstream_tag = current_tag.removesuffix("-rdna3")
    if upstream_tag != current_tag and subprocess.run(
        ["git", "rev-parse", "--verify", f"refs/tags/{upstream_tag}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0:
        return upstream_tag
    for base_ref in ("refs/remotes/origin/main", "refs/heads/main"):
        result = subprocess.run(
            ["git", "merge-base", current_tag, base_ref],
            text=True,
            capture_output=True,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    return None


def generated_notes(repo, tag, previous_tag, overview):
    notes = f"## Overview\n\n{overview.strip()}"
    if previous_tag:
        previous_commit = output(["git", "rev-parse", previous_tag]).strip()
        compare = f"https://github.com/{repo}/compare/{previous_commit}...{tag}"
        notes += f"\n\n[Full changelog]({compare})"
    return notes


def load_profile(tag):
    path = f"{tag}:{BENCHMARKS}"
    if subprocess.run(
        ["git", "rev-parse", "--verify", f"{tag}^{{commit}}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode:
        raise RuntimeError(f"previous release tag {tag!r} is not available in the checkout")
    if subprocess.run(
        ["git", "cat-file", "-e", path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode:
        return None
    return json.loads(output(["git", "show", path]))


def validate_profile(profile, tag):
    if profile.get("recorded_for_release") != tag:
        raise ValueError(
            f"{BENCHMARKS} must contain fresh timings recorded_for_release={tag!r} before publishing."
        )
    if not isinstance(profile.get("release_overview"), str) or not profile["release_overview"].strip():
        raise ValueError(f"{BENCHMARKS} must contain a concise release_overview.")
    if not profile.get("gpu") or not profile.get("driver") or not profile.get("method"):
        raise ValueError(f"{BENCHMARKS} must identify the GPU, driver, and measurement method.")
    frames = profile.get("frame_times_ms")
    if not isinstance(frames, dict) or not frames:
        raise ValueError(f"{BENCHMARKS} must contain frame_times_ms.")
    for network, times in frames.items():
        if not isinstance(times, dict) or any(
            not isinstance(times.get(resolution), (int, float)) or times[resolution] <= 0
            for resolution in RESOLUTIONS
        ):
            raise ValueError(f"{BENCHMARKS} has invalid timings for {network}.")


def render_table(headers, rows):
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def performance_notes(current, tag, previous_tag):
    validate_profile(current, tag)
    title = "## Frame-time comparison"
    previous = load_profile(previous_tag) if previous_tag else None
    if previous and previous.get("recorded_for_release") == previous_tag:
        same_setup = all(
            current[key] == previous.get(key) for key in ("gpu", "driver", "method")
        )
        rows = []
        for network, times in current["frame_times_ms"].items():
            old_times = previous["frame_times_ms"].get(network, {})
            cells = [network]
            for resolution in RESOLUTIONS:
                old = old_times.get(resolution)
                new = times[resolution]
                if not isinstance(old, (int, float)) or old <= 0:
                    cells.append(f"n/a → {new:.2f} ms")
                elif same_setup:
                    change = (new / old - 1) * 100
                    cells.append(f"{old:.2f} → {new:.2f} ms ({change:+.1f}%)")
                else:
                    cells.append(f"{old:.2f} → {new:.2f} ms")
            rows.append(cells)
            comparison = (
                f"Same setup as `{previous_tag}`: {current['gpu']}, {current['driver']}; "
                f"{current['method']} Negative percentages mean less GPU time."
                if same_setup else
                f"Previous release `{previous_tag}` used {previous['gpu']} / {previous['driver']} "
                f"({previous['method']}); current results use {current['gpu']} / {current['driver']} "
                f"({current['method']}). Values are shown side by side, but are not a controlled comparison."
            )
        return "\n\n".join((
            title,
            comparison,
            render_table(["Network / level", *RESOLUTIONS], rows),
        ))

    previous_rdna3 = current.get("previous_rdna3_release_reference")
    if previous_rdna3:
        reference = previous_rdna3
        reference_name = f"mauri870/DLSSNR-RDNA3 {reference['release_tag']}"
        same_hardware = all(
            reference.get(key) == current.get(key) for key in ("gpu", "driver")
        )
        if same_hardware:
            caveat = (
                f"Both versions were measured on {current['gpu']} with {current['driver']}. "
                "The 0.0.6 baseline was rerun from its tagged source with its own harness; both "
                "versions time the same fixed frames with 40 passes. Differences are observed, not "
                "guaranteed game-time changes; machine state can still affect results."
            )
        else:
            caveat = (
                f"The previous package was measured on {reference['gpu']}; this release was measured on "
                f"{current['gpu']}. {reference['method']} The figures are side-by-side context, not a "
                "controlled comparison, so no percentage is claimed."
            )
    else:
        reference = current.get("upstream_rdna4_reference", {})
        reference_name = f"upstream RDNA4 {reference.get('release_tag', '')}".strip()
        caveat = (
            f"The previous tag `{previous_tag}` has no RDNA3 benchmark record. The reference uses "
            f"{reference.get('gpu', 'different hardware')} and {reference.get('method', 'a different method')}; "
            "these figures are not a controlled comparison."
        )

    reference_frames = reference.get("frame_times_ms", {})
    rows = []
    network_names = list(current["frame_times_ms"])
    network_names.extend(
        network for network in reference_frames if network not in current["frame_times_ms"]
    )
    for network in network_names:
        reference_times = reference_frames.get(network, {})
        current_times = current["frame_times_ms"].get(network, {})
        previous_values = []
        current_values = []
        deltas = []
        for resolution in RESOLUTIONS:
            old = reference_times.get(resolution)
            new = current_times.get(resolution)
            previous_values.append(f"{old} ms" if old is not None else "n/a")
            current_values.append(f"{new:.2f} ms" if new is not None else "n/a")
            deltas.append(f"{new - old:+.2f} ms" if old is not None and new is not None else "n/a")
        rows.append([
            network,
            " / ".join(previous_values),
            " / ".join(current_values),
            " / ".join(deltas),
        ])

    prior_text = (
        f"The baseline is a fresh remeasurement of [{reference_name}]({reference.get('url', '')}); "
        "it replaces the published RX 7900 XTX figures."
        if previous_rdna3 else
        f"No RDNA3 benchmark record is available for `{previous_tag}`. {reference_name} is shown for context."
    )
    return "\n\n".join((
        title,
        f"{prior_text} Current measurements: {current['gpu']}, {current['driver']}; "
        f"{current['method']} {caveat}",
        render_table(
            ["Network / level", f"{reference_name} (1080p / 1440p / 4K)",
             "RDNA3 port (1080p / 1440p / 4K)", "Observed delta (current - reference, ms)"],
            rows,
        ),
    ))


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    tag = os.environ["GITHUB_REF_NAME"]
    with open(BENCHMARKS, encoding="utf-8") as benchmark_file:
        current = json.load(benchmark_file)
    previous_tag = previous_release_tag(repo, tag)
    notes = generated_notes(repo, tag, previous_tag, current["release_overview"])
    print(f"{notes}\n\n{performance_notes(current, tag, previous_tag)}")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError, RuntimeError, json.JSONDecodeError) as error:
        print(f"release notes: {error}", file=sys.stderr)
        sys.exit(1)
