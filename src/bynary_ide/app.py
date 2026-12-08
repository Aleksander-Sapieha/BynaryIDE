import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from pathlib import Path
import subprocess

from . import __version__
from bynary_ide.language import INSTRUCTIONS, OPCODES, encode
from bynary_ide.decoder import analyze, split_blocks, format_ascii

BG = "#20242b"
PANEL = "#292f38"
EDITOR_BG = "#171a20"
TEXT = "#e7eaf0"
MUTED = "#9aa4b2"

class BynaryIDE(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Bynary IDE {__version__}")
        self.geometry("1250x820")
        self.minsize(900, 600)
        self.configure(bg=BG)
        self.path = None
        self.dirty = False
        self.interpreter = "runb"
        self._refresh_job = None
        self._style()
        self._menu()
        self._toolbar()
        self._main_area()
        self._statusbar()
        self._setup_bindings()
        self.new_document()

    def _style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("TButton", padding=(9, 5))
        style.configure("Treeview", background=EDITOR_BG, foreground=TEXT,
                        fieldbackground=EDITOR_BG, rowheight=25)
        style.configure("Treeview.Heading", background=PANEL, foreground=TEXT)
        style.map("Treeview", background=[("selected", "#344b63")])

    def _menu(self):
        menu = tk.Menu(self)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label="New", accelerator="Ctrl+N", command=self.new_document)
        file_menu.add_command(label="Open…", accelerator="Ctrl+O", command=self.open_file)
        file_menu.add_command(label="Save", accelerator="Ctrl+S", command=self.save_file)
        file_menu.add_command(label="Save As…", accelerator="Ctrl+Shift+S", command=self.save_as)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.close)
        menu.add_cascade(label="File", menu=file_menu)

        build = tk.Menu(menu, tearoff=False)
        build.add_command(label="Validate / Decode", accelerator="F7", command=self.validate)
        build.add_command(label="Run source", accelerator="F5", command=self.run_source)
        build.add_command(label="Compile source", accelerator="F6", command=self.compile_source)
        build.add_command(label="Run compiled file…", command=self.run_compiled)
        build.add_command(label="Set interpreter executable…", command=self.set_interpreter)
        menu.add_cascade(label="Program", menu=build)

        ref = tk.Menu(menu, tearoff=False)
        ref.add_command(label="Instruction reference", command=self.show_reference)
        menu.add_cascade(label="Reference", menu=ref)
        self.config(menu=menu)

    def _toolbar(self):
        bar = ttk.Frame(self, padding=(8, 7))
        bar.pack(fill="x")
        for label, command in [
            ("New", self.new_document), ("Open", self.open_file),
            ("Save", self.save_file), ("Validate / Decode", self.validate),
            ("▶ Run", self.run_source), ("Compile", self.compile_source),
            ("Run .tbinc", self.run_compiled), ("Instructions", self.show_reference),
        ]:
            ttk.Button(bar, text=label, command=command).pack(side="left", padx=3)

    def _main_area(self):
        paned = ttk.Panedwindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        left = ttk.Frame(paned)
        right = ttk.Frame(paned, width=480)
        paned.add(left, weight=3)
        paned.add(right, weight=2)

        ttk.Label(left, text="BINARY SOURCE  ·  32 BITS PER BLOCK").pack(anchor="w", pady=(2, 6))
        editor_wrap = tk.Frame(left, bg=PANEL, highlightthickness=1, highlightbackground="#3b424d")
        editor_wrap.pack(fill="both", expand=True)
        self.line_numbers = tk.Text(editor_wrap, width=5, padx=7, pady=9, bg=PANEL,
                                    fg=MUTED, relief="flat", state="disabled",
                                    font=("DejaVu Sans Mono", 10), takefocus=0)
        self.line_numbers.pack(side="left", fill="y")
        self.editor = tk.Text(editor_wrap, undo=True, wrap="none", padx=10, pady=9,
                              bg=EDITOR_BG, fg=TEXT, insertbackground="white",
                              selectbackground="#394d66", relief="flat",
                              font=("DejaVu Sans Mono", 10), tabs=("4c",))
        self.editor.pack(side="left", fill="both", expand=True)
        self._vbar = ttk.Scrollbar(editor_wrap, orient="vertical", command=self.editor.yview)
        self._vbar.pack(side="right", fill="y")
        self.editor.configure(yscrollcommand=self._sync_y)
        xbar = ttk.Scrollbar(left, orient="horizontal", command=self.editor.xview)
        xbar.pack(fill="x")
        self.editor.configure(xscrollcommand=xbar.set)

        self.editor.tag_configure("opcode", foreground="#75c7ff")
        self.editor.tag_configure("operand", foreground="#d7a7ff")
        self.editor.tag_configure("data", foreground="#a6d88a")
        self.editor.tag_configure("invalid", underline=True, foreground="#ff8585")
        self.editor.bind("<<Modified>>", self._modified)
        self.editor.bind("<KeyRelease>", self._schedule_refresh)
        self.editor.bind("<ButtonRelease-1>", self._inspect_cursor)
        self.editor.bind("<MouseWheel>", self._update_line_numbers)

        ttk.Label(right, text="DECODED PROGRAM").pack(anchor="w", pady=(2, 6))
        columns = ("index", "type", "instruction", "operand", "details")
        self.tree = ttk.Treeview(right, columns=columns, show="headings", height=17)
        for col, title, width in [
            ("index", "#", 42), ("type", "Kind", 75),
            ("instruction", "Instruction", 115), ("operand", "Operand", 85),
            ("details", "Details", 170),
        ]:
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, minwidth=35, stretch=(col == "details"))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._select_block)

        ttk.Label(right, text="INSPECTOR").pack(anchor="w", pady=(10, 5))
        self.inspector = tk.Text(right, height=8, bg="#111419", fg=TEXT,
                                 relief="flat", wrap="word", padx=8, pady=7,
                                 font=("DejaVu Sans Mono", 9), state="disabled")
        self.inspector.pack(fill="x")

        ttk.Label(right, text="OUTPUT").pack(anchor="w", pady=(10, 5))
        self.output = tk.Text(right, height=7, bg="#111419", fg=TEXT,
                              relief="flat", wrap="word", padx=8, pady=7,
                              font=("DejaVu Sans Mono", 9), state="disabled")
        self.output.pack(fill="both", expand=True)
        self.output.tag_configure("error", foreground="#ff8585")
        self.output.tag_configure("ok", foreground="#9bd88f")

    def _statusbar(self):
        self.status = tk.StringVar(value="Ready")
        bar = tk.Label(self, textvariable=self.status, anchor="w",
                       bg=PANEL, fg=MUTED, padx=9, pady=4)
        bar.pack(fill="x", side="bottom")

    def _setup_bindings(self):
        self.bind_all("<Control-n>", lambda e: self.new_document())
        self.bind_all("<Control-o>", lambda e: self.open_file())
        self.bind_all("<Control-s>", lambda e: self.save_file())
        self.bind_all("<Control-Shift-S>", lambda e: self.save_as())
        self.bind_all("<F7>", lambda e: self.validate())
        self.bind_all("<F5>", lambda e: self.run_source())
        self.bind_all("<F6>", lambda e: self.compile_source())
        self.protocol("WM_DELETE_WINDOW", self.close)

    def _sync_y(self, first, last):
        self.line_numbers.yview_moveto(first)
        self._update_line_numbers()
        self._vbar.set(first, last)

    def _update_line_numbers(self, event=None):
        count = int(self.editor.index("end-1c").split(".")[0])
        value = "\n".join(str(n) for n in range(1, count + 1))
        self.line_numbers.configure(state="normal")
        self.line_numbers.delete("1.0", "end")
        self.line_numbers.insert("1.0", value)
        self.line_numbers.configure(state="disabled")
        self.line_numbers.yview_moveto(self.editor.yview()[0])

    def _modified(self, event=None):
        if self.editor.edit_modified():
            self.dirty = True
            self.editor.edit_modified(False)
            self._update_title()
            self._update_line_numbers()
            self._schedule_refresh()

    def _schedule_refresh(self, event=None):
        if self._refresh_job:
            self.after_cancel(self._refresh_job)
        self._refresh_job = self.after(180, self.refresh_analysis)

    def _source(self):
        return self.editor.get("1.0", "end-1c")

    def _confirm_save_for_run(self):
        if not self.dirty:
            return True

        answer = messagebox.askyesnocancel(
            "Unsaved changes",
            "Save changes before running?"
        )

        if answer is None:
            return False

        if answer:
            return self.save_file()

        return True

    def refresh_analysis(self):
        self._refresh_job = None
        for tag in ("opcode", "operand", "data", "invalid"):
            self.editor.tag_remove(tag, "1.0", "end")
        try:
            blocks = analyze(self._source())
        except ValueError as exc:
            self._populate_tree([])
            self.status.set(str(exc))
            self._inspect_text(str(exc))
            return

        self._populate_tree(blocks)
        for block in blocks:
            line = block.index + 1
            if block.kind == "instruction":
                self.editor.tag_add("opcode", f"{line}.0", f"{line}.8")
                self.editor.tag_add("operand", f"{line}.8", f"{line}.32")
            elif block.kind == "string-data":
                self.editor.tag_add("data", f"{line}.0", f"{line}.32")
            else:
                self.editor.tag_add("invalid", f"{line}.0", f"{line}.32")

        invalid = [b for b in blocks if b.kind == "invalid" or b.note.startswith("STRING expects")]
        if invalid:
            self.status.set(f"{len(invalid)} validation issue(s) · {len(blocks)} block(s)")
        else:
            self.status.set(f"Valid structure · {len(blocks)} block(s)")
        self._update_line_numbers()

    def _populate_tree(self, blocks):
        self.tree.delete(*self.tree.get_children())
        for b in blocks:
            if b.kind == "instruction":
                details = b.note or f"opcode {INSTRUCTIONS[b.instruction]:08b}"
                row = (b.index + 1, "Instruction", b.instruction, b.operand, details)
            elif b.kind == "string-data":
                row = (b.index + 1, "String data", "ASCII", b.data_value, b.note)
            else:
                row = (b.index + 1, "Invalid", "—", "—", b.note)
            self.tree.insert("", "end", iid=str(b.index), values=row)

    def _inspect_text(self, text):
        self.inspector.configure(state="normal")
        self.inspector.delete("1.0", "end")
        self.inspector.insert("1.0", text)
        self.inspector.configure(state="disabled")

    def _inspect_cursor(self, event=None):
        try:
            line = int(self.editor.index("insert").split(".")[0]) - 1
            blocks = analyze(self._source())
            block = next((b for b in blocks if b.index == line), None)
            if block:
                self._show_block(block)
        except (ValueError, StopIteration):
            pass

    def _select_block(self, event=None):
        selected = self.tree.selection()
        if not selected:
            return
        try:
            blocks = analyze(self._source())
            index = int(selected[0])
            block = next(b for b in blocks if b.index == index)
            self._show_block(block)
            self.editor.mark_set("insert", f"{index + 1}.0")
            self.editor.see(f"{index + 1}.0")
        except (ValueError, StopIteration):
            pass

    def _show_block(self, b):
        lines = [f"Block: {b.index + 1}", f"Bits:  {b.bits}",
                 f"Type:  {b.kind}"]
        if b.kind == "instruction":
            lines += [f"Opcode: {INSTRUCTIONS[b.instruction]} ({INSTRUCTIONS[b.instruction]:08b})",
                      f"Name:   {b.instruction}", f"Operand: {b.operand} (0x{b.operand:06X})"]
        elif b.kind == "string-data":
            lines += [f"Value:  {b.data_value}", f"ASCII:  {format_ascii(b.data_value)}"]
        if b.note:
            lines.append(f"Note:   {b.note}")
        self._inspect_text("\n".join(lines))

    def _log(self, message, tag=None):
        self.output.configure(state="normal")
        self.output.insert("end", str(message) + "\n", tag or ())
        self.output.see("end")
        self.output.configure(state="disabled")

    def _update_title(self):
        name = self.path.name if self.path else "Untitled.tbin"
        self.title(f"Bynary IDE {__version__} — {name}{' *' if self.dirty else ''}")

    def _confirm_discard(self):
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel("Unsaved changes", "Save changes before continuing?")
        if answer is None:
            return False
        if answer:
            return self.save_file()
        return True

    def new_document(self):
        if not self._confirm_discard():
            return
        self.editor.delete("1.0", "end")
        self.path = None
        self.dirty = False
        self.interpreter = "runb"
        self.editor.edit_modified(False)
        self._update_title()
        self.refresh_analysis()

    def open_file(self):
        if not self._confirm_discard():
            return
        filename = filedialog.askopenfilename(
            filetypes=[("Bynary source", "*.tbin"), ("All files", "*.*")]
        )
        if not filename:
            return
        try:
            text = Path(filename).read_text(encoding="ascii")
        except (OSError, UnicodeError) as exc:
            messagebox.showerror("Open failed", str(exc))
            return
        compact = "".join(text.split())
        # Display in canonical one-block-per-line form where possible.
        if compact and set(compact) <= {"0", "1"} and len(compact) % 32 == 0:
            text = "\n".join(compact[i:i+32] for i in range(0, len(compact), 32))
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", text)
        self.editor.edit_modified(False)
        self.path = Path(filename)
        self.dirty = False
        self._update_title()
        self.refresh_analysis()
        self._log(f"Opened {self.path}")

    def save_file(self):
        if self.path is None:
            return self.save_as()
        try:
            self.path.write_text(self._source().strip() + "\n", encoding="ascii")
        except (OSError, UnicodeError) as exc:
            messagebox.showerror("Save failed", str(exc))
            return False
        self.dirty = False
        self._update_title()
        self._log(f"Saved {self.path}")
        return True

    def save_as(self):
        filename = filedialog.asksaveasfilename(
            defaultextension=".tbin",
            filetypes=[("Bynary source", "*.tbin"), ("All files", "*.*")]
        )
        if not filename:
            return False
        self.path = Path(filename)
        return self.save_file()

    def validate(self):
        self.refresh_analysis()
        try:
            blocks = analyze(self._source())
        except ValueError as exc:
            self._log(f"INVALID: {exc}", "error")
            return
        issues = []
        for b in blocks:
            if b.kind == "invalid":
                issues.append(f"Block {b.index + 1}: {b.note}")
            if b.kind == "instruction" and b.note:
                issues.append(f"Block {b.index + 1}: {b.note}")
        if issues:
            for issue in issues:
                self._log(issue, "error")
            self._log(f"Validation failed: {len(issues)} issue(s).", "error")
        else:
            self._log(f"Validation successful: {len(blocks)} block(s), all opcodes recognized.", "ok")


    def set_interpreter(self):
        value = simpledialog.askstring(
            "Bynary interpreter",
            "Interpreter executable or path:",
            initialvalue=self.interpreter,
            parent=self,
        )
        if value and value.strip():
            self.interpreter = value.strip()
            self._log(f"Interpreter set to: {self.interpreter}")

    def _runb_command(self, action, file_path):
        import shutil
        executable = self.interpreter
        if not ("/" in executable or "\\" in executable):
            found = shutil.which(executable)
            if found:
                executable = found
        return [executable, action, str(file_path.resolve())]

    def _execute_runb(self, action, file_path):
        import shutil
        if not file_path.is_file():
            self._log(f"File does not exist: {file_path}", "error")
            return

        command = self._runb_command(action, file_path)
        if not ("/" in command[0] or "\\" in command[0]) and shutil.which(command[0]) is None:
            self._log(
                f"Cannot find interpreter executable '{self.interpreter}'. "
                "Check PATH or use Program → Set interpreter executable.",
                "error",
            )
            return

        self._log("$ " + " ".join(command))
        try:
            result = subprocess.run(
                command,
                cwd=str(file_path.resolve().parent),
                capture_output=True,
                text=True,
                errors="replace",
                timeout=120,
            )
            if result.stdout:
                self._log(result.stdout.rstrip())
            if result.stderr:
                self._log(result.stderr.rstrip(), "error" if result.returncode else None)
            if result.returncode == 0:
                self._log(f"runb {action} completed successfully.", "ok")
            else:
                self._log(f"runb {action} exited with code {result.returncode}.", "error")
        except subprocess.TimeoutExpired:
            self._log(f"runb {action} timed out after 120 seconds.", "error")
        except OSError as exc:
            self._log(f"Could not launch interpreter: {exc}", "error")

    def run_source(self):
        if not self._confirm_save_for_run():
            return
        if self.path is None:
            return
        if self.path.suffix.lower() not in (".tbin", ".tbinc"):
            self._log("Run expects a .tbin or .tbinc file.", "error")
            return
        self._execute_runb("run", self.path)

    def compile_source(self):
        if not self._confirm_save_for_run():
            return
        if self.path is None:
            return
        if self.path.suffix.lower() != ".tbin":
            self._log("Compile expects a .tbin source file.", "error")
            return
        self._execute_runb("compile", self.path)
        expected = self.path.with_suffix(".tbinc")
        self._log(f"Expected compiled output (if runb uses the same basename): {expected}")

    def run_compiled(self):
        filename = filedialog.askopenfilename(
            title="Select compiled Bynary program",
            filetypes=[("Compiled Bynary", "*.tbinc"), ("All files", "*.*")]
        )
        if filename:
            self._execute_runb("run", Path(filename))

    def show_reference(self):
        win = tk.Toplevel(self)
        win.title("Bynary instruction reference")
        win.geometry("470x620")
        tree = ttk.Treeview(win, columns=("name", "decimal", "binary"), show="headings")
        for col, title, width in [("name", "Instruction", 170), ("decimal", "Opcode", 90), ("binary", "8-bit binary", 150)]:
            tree.heading(col, text=title)
            tree.column(col, width=width)
        tree.pack(fill="both", expand=True, padx=10, pady=10)
        for name, value in INSTRUCTIONS.items():
            tree.insert("", "end", values=(name, value, f"{value:08b}"))
        ttk.Label(win, text="Operands are unsigned 24-bit integers (0–16,777,215).").pack(pady=(0, 10))

    def close(self):
        if self._confirm_discard():
            self.destroy()

def main():
    BynaryIDE().mainloop()
