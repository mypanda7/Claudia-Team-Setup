"""(card 884) `hub_wait.py <hub.py> wait ...`: the listener, with hub.py imported instead of run.
A script run directly keeps its compiler's memory for as long as it runs; an import frees it, and reads the cached
bytecode from the second start on (so the wrapper passes no -B here). The hub.py path stays right before `wait`, so the
command line still reads `hub.py wait`. Only `wait`: the answered-gate hook knows hub.py and hub-chat.sh, not this file.
Nothing is printed here: a listener's stderr is what a session is woken with."""
import importlib.util
import os
import sys

if __name__ == "__main__":
    if sys.argv[2:3] != ["wait"]:
        sys.exit(1)  # never 2: that wakes the session
    path = os.path.abspath(sys.argv[1])
    sys.argv = [path] + sys.argv[2:]
    try:
        spec = importlib.util.spec_from_file_location("hub", path)
        hub = sys.modules["hub"] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hub)
    except Exception:  # a damaged cache: start the old way (stdin is not read yet)
        import runpy
        try:
            os.remove(importlib.util.cache_from_source(path))  # so the next start writes it again
        except OSError:
            pass
        runpy.run_path(path, run_name="__main__")
    else:
        hub.main()
