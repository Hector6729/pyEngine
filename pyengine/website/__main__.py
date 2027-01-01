import argparse
import time

from pyengine.core import ProjectError

from . import export, serve


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m pyengine.website",
                                     description="Turn a project into a website.")
    parser.add_argument("project", help="project folder")
    parser.add_argument("out", help="folder to put the website in")
    parser.add_argument("--name")
    parser.add_argument("--serve", action="store_true", help="then try it on this computer")
    args = parser.parse_args(argv)
    try:
        target = export(args.project, args.out, args.name)
    except (ProjectError, OSError) as error:
        print(f"Error: {error}", flush=True)
        return 1
    print(f"Website: {target}", flush=True)
    if args.serve:
        _, address = serve(target)
        print(f"Open {address}  (Ctrl+C stops)", flush=True)
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
