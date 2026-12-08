all:
	@python3 -m PyInstaller src/main.py src/bynary_ide/*.py --onefile --name bynaryide

install: all
	@install -m 755 dist/bynaryide /usr/local/bin/bynaryide