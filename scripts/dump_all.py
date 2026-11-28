#!/usr/bin/env python3
"""
Decompose and parse all event flow files. Python equivalent of dump_all.ps1.

This script:
1. Takes compressed .bfevfl.zs files (from extract_flows.py output)
2. Decompresses them using ZsDic.pack dictionaries
3. Parses event flow structure
4. Generates text summaries and optional Graphviz DOT files

Usage:
    python scripts/extract_flows.py --nup "ROM.nup" --output ./tmp/flows
    python scripts/dump_all.py --nup "ROM.nup" --zsdic ZsDic.pack --input ./tmp/flows --output ./tmp/events
    
Or in one go:
    python scripts/dump_all.py --nup "ROM.nup" --zsdic ZsDic.pack --output ./tmp/events [--dot]
"""

import argparse
import collections
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent.parent / "nup" / "tools" / "nup"))

try:
    import evfl
    from evfl.event import (
        ActionEvent,
        ForkEvent,
        JoinEvent,
        ReturnEvent,
        SubFlowEvent,
        SubFlowSwitchEvent,
        SwitchEvent,
    )
    from nup.read import NupReader
    from nup.access import iter_children
except ImportError as e:
    print(f"Error: Missing required packages. Install with:\n  pip install -e .", file=sys.stderr)
    sys.exit(1)

try:
    from oot_randomizer.byml7 import parse_byml7
    from oot_randomizer.nup_chest_patcher import _decompress, _load_dicts_from_sarc
except ImportError:
    print("Error: oot_randomizer module not found. Run from project root.", file=sys.stderr)
    sys.exit(1)


def _byml_lines(obj, path: str = "") -> list[str]:
    """Flatten a parsed BYML tree into one 'Path.To[0].Key = value' line per leaf."""
    if isinstance(obj, dict):
        out: list[str] = []
        for key, value in obj.items():
            out += _byml_lines(value, f"{path}.{key}" if path else str(key))
        return out
    if isinstance(obj, list):
        out = []
        for i, value in enumerate(obj):
            out += _byml_lines(value, f"{path}[{i}]")
        return out
    return [f"{path} = {obj!r}"]


def _name(ref) -> str:
    """Get the name of an event reference, or '(end)' if None."""
    target = getattr(ref, "v", None)
    return target.name if target is not None else "(end)"


def _link_lines(dd) -> list[str]:
    """Get event link info (next, forks, join)."""
    if isinstance(dd, ForkEvent):
        return [
            "    forks: " + ", ".join(_name(f) for f in dd.forks),
            f"    join: {_name(dd.join)}",
        ]
    if not hasattr(dd, "nxt"):
        return []
    return [f"    next: {_name(dd.nxt)}"]


def _params_of(container) -> str:
    """Get parameter dict as string."""
    return str(container.data) if container else ""


def _short_params(container, limit: int = 120) -> str:
    """Get short parameter string for display, truncated if needed."""
    data = container.data if container else {}
    text = ", ".join(f"{k}={v}" for k, v in data.items())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _target(ref):
    """Get the target of an event reference."""
    return getattr(ref, "v", None)


def _dot_quote(text) -> str:
    """Quote text for Graphviz DOT format."""
    escaped = str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _dot_event_edges(ev_name: str, dd) -> list[str]:
    """Edges leaving one event: fork branches, switch cases, or the next event."""
    if isinstance(dd, ForkEvent):
        edges = [
            f'  {_dot_quote(ev_name)} -> {_dot_quote(_target(f).name)} [label="fork {i}"];'
            for i, f in enumerate(dd.forks) if _target(f) is not None
        ]
        if _target(dd.join) is not None:
            edges.append(f'  {_dot_quote(ev_name)} -> {_dot_quote(_target(dd.join).name)} [label="join", style=dashed];')
        return edges
    if isinstance(dd, (SwitchEvent, SubFlowSwitchEvent)):
        return [
            f'  {_dot_quote(ev_name)} -> {_dot_quote(_target(ref).name)} [label="case {key}"];'
            for key, ref in sorted(dd.cases.items()) if _target(ref) is not None
        ]
    target = _target(getattr(dd, "nxt", None))
    return [f'  {_dot_quote(ev_name)} -> {_dot_quote(target.name)};'] if target is not None else []


def _timeline_lines(tl) -> list[str]:
    """Get text lines describing a timeline."""
    lines = [
        f"TIMELINE {tl.name} duration={tl.duration} "
        f"actors={[a.identifier.name for a in tl.actors]}",
        f"subtimelines: {[s.name for s in tl.subtimelines]}",
    ]
    for cut in tl.cuts:
        lines.append(f"CUT {cut.name} t={cut.start_time} {_params_of(cut.params)}")
    for clip in sorted(tl.clips, key=lambda c: c.start_time):
        lines.append(
            f"CLIP t={clip.start_time} d={clip.duration} "
            f"{clip.actor.v.identifier.name} {clip.actor_action.v.v} {_params_of(clip.params)}"
        )
    for o in tl.oneshots:
        lines.append(
            f"ONESHOT t={o.time} {o.actor.v.identifier.name} {o.actor_action.v.v} {_params_of(o.params)}"
        )
    for trg in tl.triggers:
        clip = trg.clip.v
        lines.append(
            f"TRIGGER {trg.type.name} t={trg.get_trigger_time()} "
            f"clip={clip.actor_action.v.v}@{clip.start_time}"
        )
    return lines


def _flowchart_dot(flow_name: str, fc) -> str:
    """Generate Graphviz DOT for a flowchart: entry points, events, and flow links."""
    nodes: list[str] = []
    edges: list[str] = []
    external: set[str] = set()

    def external_flow(flow: str, label: str) -> str:
        node_id = f"flow:{flow}"
        if node_id not in external:
            external.add(node_id)
            nodes.append(
                f"  {_dot_quote(node_id)} [label={_dot_quote(label)}, shape=box3d, style=filled, fillcolor=lightgrey];"
            )
        return node_id

    # Entry points
    for entry in fc.entry_points:
        entry_id = f"entry:{entry.name}"
        nodes.append(
            f"  {_dot_quote(entry_id)} [label={_dot_quote(entry.name)}, shape=doublecircle, style=filled, fillcolor=gold];"
        )
        start = _target(entry.main_event)
        if start is not None:
            edges.append(f'  {_dot_quote(entry_id)} -> {_dot_quote(start.name)} [label="start"];')

    # Events
    for ev in fc.events:
        dd = ev.data
        if isinstance(dd, ActionEvent):
            action = str(dd.actor_action.v)
            label = f"{ev.name}\n{dd.actor.v.identifier.name}.{action}\n{_short_params(dd.params)}"
            fill = "white"
            if action == "EventTransition":
                # Plays another flow or timeline by name
                fill = "lightblue"
                event_name = dd.params.data.get("EventName", "") if dd.params else ""
                flow_id = external_flow(event_name, event_name)
                edges.append(f'  {_dot_quote(ev.name)} -> {_dot_quote(flow_id)} [label="transition", style=dashed, color=blue];')
            nodes.append(f"  {_dot_quote(ev.name)} [label={_dot_quote(label)}, shape=box, style=filled, fillcolor={fill}];")
        elif isinstance(dd, SwitchEvent):
            label = f"{ev.name}\nSWITCH {dd.actor.v.identifier.name}\n{dd.actor_query.v}\n{_short_params(dd.params)}"
            nodes.append(f"  {_dot_quote(ev.name)} [label={_dot_quote(label)}, shape=diamond];")
        elif isinstance(dd, (SubFlowEvent, SubFlowSwitchEvent)):
            flow_id = external_flow(dd.res_flowchart_name, f"{dd.res_flowchart_name}\n@{dd.entry_point_name}")
            label = f"{ev.name}\nSUB {dd.res_flowchart_name}\n@{dd.entry_point_name}"
            nodes.append(f"  {_dot_quote(ev.name)} [label={_dot_quote(label)}, shape=component];")
            edges.append(f'  {_dot_quote(ev.name)} -> {_dot_quote(flow_id)} [label="call", style=dashed, color=blue];')
        elif isinstance(dd, ForkEvent):
            label = f"{ev.name}\nFORK"
            nodes.append(f"  {_dot_quote(ev.name)} [label={_dot_quote(label)}, shape=trapezium];")
        elif isinstance(dd, JoinEvent):
            label = f"{ev.name}\nJOIN"
            nodes.append(f"  {_dot_quote(ev.name)} [label={_dot_quote(label)}, shape=invtrapezium];")
        elif isinstance(dd, ReturnEvent):
            label = f"{ev.name}\nRETURN {dd.value}"
            nodes.append(f"  {_dot_quote(ev.name)} [label={_dot_quote(label)}, shape=octagon];")
        else:
            nodes.append(f"  {_dot_quote(ev.name)} [label={_dot_quote(ev.name)}, shape=box, style=dotted];")
        edges.extend(_dot_event_edges(ev.name, dd))

    return "\n".join([
        f"digraph {_dot_quote(flow_name)} {{",
        "  rankdir=LR;",
        '  node [fontname="Consolas", fontsize=10];',
        f"  label={_dot_quote(flow_name)};",
        *nodes,
        *edges,
        "}",
        "",
    ])


def process_flow_file(input_path: Path, dicts, output_dir: Path, generate_dot: bool = False) -> bool:
    """
    Process one flow file: decompress, parse, and generate output.
    
    Args:
        input_path: Path to .bfevfl.zs file
        dicts: ZSTD dictionaries from ZsDic.pack
        output_dir: Directory for output files
        generate_dot: Whether to generate Graphviz DOT files
    
    Returns:
        True if successful
    """
    try:
        # Decompress
        compressed = input_path.read_bytes()
        raw = _decompress(compressed, dicts)
        
        # Save decompressed
        raw_path = output_dir / "raw" / (input_path.name + ".raw")
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_bytes(raw)
        
        lines: list[str] = []
        
        # Detect file type
        if raw[:2] in (b"YB", b"BY"):
            # BYML file
            lines = _byml_lines(parse_byml7(raw))
        elif raw[:8] != b"BFEVFL\x00\x00":
            print(f"  Warning: Not an event flow or BYML (magic {raw[:4]!r})", file=sys.stderr)
            return False
        else:
            # Event flow
            flow = evfl.EventFlow()
            flow.read(raw)
            fc = flow.flowchart
            
            if fc:
                counts = dict(collections.Counter(type(e.data).__name__ for e in fc.events))
                lines.append(f"events: {len(fc.events)} {counts}")
                
                for entry in fc.entry_points:
                    lines.append(f"ENTRY {entry.name} -> {_name(entry.main_event)}")
                
                for ev in fc.events:
                    dd = ev.data
                    if isinstance(dd, ActionEvent):
                        params = dd.params.data if dd.params else ""
                        lines.append(f"{ev.name} ACT {dd.actor.v.identifier.name} {dd.actor_action.v} {params}")
                    elif isinstance(dd, SwitchEvent):
                        cases = {k: v.v.name for k, v in dd.cases.items()}
                        params = dd.params.data if dd.params else ""
                        lines.append(f"{ev.name} SW {dd.actor.v.identifier.name} {dd.actor_query.v} {cases} {params}")
                    elif isinstance(dd, SubFlowEvent):
                        params = dd.params.data if dd.params else ""
                        lines.append(f"{ev.name} SUB {dd.res_flowchart_name} {dd.entry_point_name} {params}")
                    elif isinstance(dd, ForkEvent):
                        lines.append(f"{ev.name} FORK")
                    elif isinstance(dd, JoinEvent):
                        lines.append(f"{ev.name} JOIN")
                    lines.extend(_link_lines(dd))
                
                # Generate Graphviz DOT if requested
                if generate_dot:
                    dot_path = output_dir / (input_path.name + ".dot")
                    dot_path.write_text(_flowchart_dot(input_path.name, fc), encoding="utf-8")
        
        # Write text summary
        txt_path = output_dir / (input_path.name + ".txt")
        txt_path.write_text("\n".join(lines), encoding="utf-8")
        
        return True
        
    except Exception as e:
        print(f"  Error processing {input_path.name}: {e}", file=sys.stderr)
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Decompose and parse all event flow files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Extract flows from NUP, then decompose
  python scripts/extract_flows.py --nup "ROM.nup" --output ./tmp/flows
  python scripts/dump_all.py --nup "ROM.nup" --zsdic ZsDic.pack --input ./tmp/flows --output ./tmp/events --dot
  
  # Or extract and decompose in one step
  python scripts/dump_all.py --nup "ROM.nup" --zsdic ZsDic.pack --output ./tmp/events --dot
        """,
    )
    parser.add_argument(
        "--nup",
        required=True,
        help="Path to the OOT NUP ROM file",
    )
    parser.add_argument(
        "--zsdic",
        required=True,
        help="Path to ZsDic.pack",
    )
    parser.add_argument(
        "--input",
        default=None,
        help="Directory with compressed .bfevfl.zs files (default: auto-extract from NUP)",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output directory for parsed files",
    )
    parser.add_argument(
        "--dot",
        action="store_true",
        help="Generate Graphviz DOT files for flowcharts",
    )
    
    args = parser.parse_args()
    
    # Load dictionaries
    zsdic_path = Path(args.zsdic)
    if not zsdic_path.exists():
        print(f"Error: ZsDic.pack not found: {zsdic_path}", file=sys.stderr)
        return 1
    
    print(f"Loading ZsDic.pack from: {zsdic_path}")
    dicts = _load_dicts_from_sarc(zsdic_path.read_bytes())
    
    # Determine input directory
    if args.input is None:
        # Auto-extract from NUP
        input_dir = Path(args.output) / "tmp_flows"
        print(f"Extracting flows from NUP to: {input_dir}")
        
        from extract_flows import extract_flows
        if extract_flows(args.nup, input_dir) != 0:
            return 1
    else:
        input_dir = Path(args.input)
    
    if not input_dir.exists():
        print(f"Error: Input directory not found: {input_dir}", file=sys.stderr)
        return 1
    
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Process all flow files
    print(f"\nProcessing flow files from: {input_dir}")
    flow_files = sorted(input_dir.glob("*.bfevfl.zs"))
    
    if not flow_files:
        print(f"No .bfevfl.zs files found in {input_dir}", file=sys.stderr)
        return 1
    
    success_count = 0
    for flow_file in flow_files:
        sys.stdout.write(f"\r  Processing: {flow_file.name:<60}")
        sys.stdout.flush()
        
        if process_flow_file(flow_file, dicts, output_dir, args.dot):
            success_count += 1
    
    print(f"\n✓ Processed {success_count}/{len(flow_files)} event flow files")
    print(f"Output: {output_dir.resolve()}")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
