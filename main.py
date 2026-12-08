"""CHAOSCRYPT entry point.  Run:  python main.py"""
import sys


def main() -> int:
    try:
        import customtkinter  # noqa: F401
    except ImportError:
        print("customtkinter is not installed. Run:  pip install -r requirements.txt")
        return 1
    from gui.app import ChaosCryptApp
    app = ChaosCryptApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
