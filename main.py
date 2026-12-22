# -*- coding: utf-8 -*-
"""시작점: python main.py"""
from db import init_db
from ui_main import App


def main():
    init_db()
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
