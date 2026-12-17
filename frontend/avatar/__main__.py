"""Offline authoring CLI. Run with python -m frontend.avatar."""
import argparse
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication

from .motion import Motion, retarget


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, args in {
        "sheet": ("output",), "neutral": ("output",), "technical": ("output",),
        "retarget": ("input", "output"), "extract": ("video", "output"),
        "inspect-landmarks": ("input", "output"),
        "export": ("input", "output"), "preview": ("input",),
    }.items():
        command = commands.add_parser(name)
        for arg in args:
            command.add_argument(arg, type=Path)
    extraction = commands.choices["extract"]
    extraction.add_argument("--source", required=True)
    extraction.add_argument("--permission", required=True)
    extraction.add_argument("--mirrored", action="store_true")
    extraction.add_argument("--allow-cfr-fallback", action="store_true")
    inspection = commands.choices["inspect-landmarks"]
    inspection.add_argument("--video", type=Path, help="Exact original video for source overlays")
    inspection.add_argument("--frames", type=int, nargs="+", default=(),
                            help="One-based source frames (defaults to first, middle and last)")
    commands.choices["retarget"].add_argument("--raw-tracking", action="store_true")
    commands.choices["retarget"].add_argument("--one-handed", choices=("left", "right"),
                                             help="Active side of a confirmed one-handed sign")
    rendering = commands.choices["export"]
    rendering.add_argument("--id", required=True)
    rendering.add_argument("--size", type=int, default=768)
    rendering.add_argument("--fps", type=int, default=24)
    rendering.add_argument("--allow-gaps", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "extract":
            from .extract import extract
            frames = extract(args.video, args.output, args.source, args.permission,
                             mirrored=args.mirrored, fallback=args.allow_cfr_fallback)
            print(f"Tracked {frames} source frames to {args.output}")
        elif args.command == "inspect-landmarks":
            from .tracking_review import inspect_capture
            count = inspect_capture(args.input, args.output, video=args.video, frames=args.frames)
            print(f"Wrote coverage for {count} source frames to {args.output}")
        elif args.command == "retarget":
            motion = retarget(args.input, stabilize_tracking=not args.raw_tracking, active_side=args.one_handed)
            motion.save(args.output)
            print(f"Retargeted {sum(frame is not None for frame in motion.frames)}/{len(motion.frames)} complete poses")
        elif args.command == "technical":
            from .technical import sequence
            times, frames = zip(*sequence())
            Motion(list(times), list(frames), {"source": "Signroom authored mechanical fixture"},
                   {"global": ["Technical articulation fixture. No ASL meaning."]}, True).save(args.output)
        else:
            app = QGuiApplication([sys.argv[0]])
            if args.command == "export":
                from .export import export
                meta = export(Motion.load(args.input), args.output, args.id,
                              size=args.size, fps=args.fps, allow_gaps=args.allow_gaps)
                print(f"Rendered {meta['frameCount']} transparent PNGs to {args.output}")
            elif args.command == "preview":
                from .preview import preview
                return preview(app, args.input)
            else:
                from .inspection import inspection_sheet
                from .render import Renderer
                from .rig import neutral
                renderer = Renderer()
                image = inspection_sheet(renderer) if args.command == "sheet" else renderer.image(neutral(), 2048)
                args.output.parent.mkdir(parents=True, exist_ok=True)
                if not image.save(str(args.output)):
                    raise OSError(f"Could not save {args.output}")
    except (OSError, ValueError, KeyError, RuntimeError, ImportError) as error:
        parser.exit(2, f"Avatar authoring: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
