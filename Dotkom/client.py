import tkinter as tk
from tkinter import ttk
from tkinter import messagebox, scrolledtext
import threading
import json
import time
from datetime import datetime
import os
from features.better_udp_socket import BetterUDPSocket
import speech_recognition as sr

DEST_PORT = 42234

class ChatClientGUI:
    def __init__(self, root, name, server_ip, client_port, dest_port=DEST_PORT):
        self.root = root
        self.root.resizable(width=False, height=True)
        self.root.configure(bg='#1e1e1e') 
        self.root.title(f"Chatroom - {name}")
        self.CLIENT_NAME = name
        self.SERVER_ADDR = (server_ip, dest_port)
        self.SRC_PORT = client_port
        self.sock = BetterUDPSocket()
        self.running = True

        self.placeholder = "Type your message here"
        self.setup_ui()

        try:
            self.sock.bind(("0.0.0.0", self.SRC_PORT))
            self.sock.connect(self.SERVER_ADDR, self.SRC_PORT, dest_port)
            self.print_message(f"[CLIENT] Handshake successful. Connected as '{name}'.", server=True)
        except Exception as e:
            messagebox.showerror("Connection Failed", str(e))
            self.root.destroy()
            return

        threading.Thread(target=self.listen_for_messages, daemon=True).start()
        threading.Thread(target=self.heartbeat_sender, daemon=True).start()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        
    def setup_ui(self):
        style = ttk.Style()
        style.theme_use('default')
        style.configure("Dark.Vertical.TScrollbar",
            gripcount=0,
            background="#404040",
            troughcolor="#202020",
            bordercolor="#202020",
            arrowcolor="#B0E0E6",
            relief="flat",
            borderwidth=0,
            lightcolor="#404040",
            darkcolor="#404040",
            highlightthickness=0
        )
        style.map("Dark.Vertical.TScrollbar",
            background=[("active", "#606060"), ("!active", "#404040")]
        )

        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        container = tk.Frame(self.root, bg="#212121")
        container.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(container, bg="#212121", highlightthickness=0)
        vscroll = ttk.Scrollbar(
            container, orient=tk.VERTICAL,
            style="Dark.Vertical.TScrollbar",
            command=self.canvas.yview
        )
        vscroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.canvas.configure(yscrollcommand=vscroll.set)

        self.bubble_frame = tk.Frame(self.canvas, bg="#212121")
        self.canvas.create_window((0,0), window=self.bubble_frame, anchor="nw")

        def on_configure(event):
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))

        self.bubble_frame.bind("<Configure>", on_configure)
        self.bubble_window = self.canvas.create_window(
            (0, 0),
            window=self.bubble_frame,
            anchor="nw",
            width=self.canvas.winfo_reqwidth()
        )

        def on_canvas_resize(event):
            self.canvas.itemconfigure(self.bubble_window, width=event.width)
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            self.canvas.yview_moveto(1.0)

        self.canvas.bind("<Configure>", on_canvas_resize)

        entry_frame = tk.Frame(self.root, bg='#303030')
        entry_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=(0,10))
        self.root.grid_rowconfigure(1, weight=0)

        entry_frame = tk.Frame(self.root, bg='#303030')
        entry_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=(0,10))
        entry_frame.grid_columnconfigure(0, weight=1)

        self.entry = tk.Entry(
            entry_frame,
            fg='#C0C0C0',
            bg='#303030',
            insertbackground='#B0E0E6'
        )
        self.entry.insert(0, self.placeholder)
        self.entry.grid(row=0, column=0, sticky="ew", padx=(0,5))

        self.record_btn = tk.Button(
            entry_frame,
            text="🎤",
            width=3,
            command=self.toggle_recording,
            bg='#303030',
            fg='#B0E0E6',
            activebackground='#505050',
            activeforeground='#B0E0E6',
            relief=tk.FLAT,
            borderwidth=0 
        )
        self.record_btn.grid(row=0, column=1)

        self.entry.bind("<FocusIn>", self.clear_placeholder)
        self.entry.bind("<FocusOut>", self.add_placeholder)
        self.entry.bind("<Return>", self.send_message)

        self.is_recording = False
        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()


    def clear_placeholder(self, event):
        if self.entry.get() == self.placeholder:
            self.entry.delete(0, tk.END)
            self.entry.config(fg='#B0E0E6')

    def add_placeholder(self, event):
        if not self.entry.get():
            self.entry.insert(0, self.placeholder)
            self.entry.config(fg='#C0C0C0')


    def toggle_recording(self):
        if self.is_recording:
            self.is_recording = False
            self.record_btn.config(relief=tk.RAISED, text="🎤")
        else:
            self.is_recording = True
            self.record_btn.config(relief=tk.SUNKEN, text="⏹️")
            threading.Thread(target=self.record_voice, daemon=True).start()

    def record_voice(self):
        with self.microphone as source:
            self.print_message("[CLIENT] Listening...", server=True)
            self.recognizer.adjust_for_ambient_noise(source)
            try:
                audio = self.recognizer.listen(source, timeout=5)
                text = self.recognizer.recognize_google(audio)
                self.entry.delete(0, tk.END)
                self.entry.insert(0, text)
                self.clear_placeholder(None)
            except sr.WaitTimeoutError:
                self.print_message("[CLIENT] Listening timed out.", server=True)
            except sr.UnknownValueError:
                self.print_message("[CLIENT] Could not understand audio.", server=True)
            except sr.RequestError as e:
                self.print_message(f"[CLIENT] Speech service error: {e}", server=True)
            finally:
                self.is_recording = False
                self.record_btn.config(relief=tk.RAISED, text="🎤")

    def print_message(self, message, server=False):
        if server:
            text_color, bubble_bg = "#CCCCCC", "#212121"
            side, justify = "center", "center"
            name, body, ts = "", message, ""
        else:
            try:
                header, body = message.split("]: ", 1)
                name, ts = header.split(" [", 1)
                ts = ts.strip()
            except ValueError:
                name, body, ts = "", message, ""
            if name == self.CLIENT_NAME:
                text_color, bubble_bg = "#5d5d5d", "#B0E0E6"
                side, justify = "e", "right"
            else:
                text_color, bubble_bg = "#B0E0E6", "#404040"
                side, justify = "w", "left"

        container = tk.Frame(self.bubble_frame, bg="#212121")
        padx = (10,2) if side=="w" else (2,10) if side=="e" else 0
        container.pack(anchor=side, pady=4, padx=padx, fill="x")

        if name:
            tk.Label(
                container,
                text=name,
                font=("Consolas", 9, "bold"),
                fg=text_color,
                bg="#212121"
            ).pack(anchor=side, padx=8)

        wrap = max(200, int(self.canvas.winfo_width() * 0.6))
        tk.Label(
            container,
            text=body,
            font=("Consolas", 10),
            fg=text_color,
            bg=bubble_bg,
            wraplength=wrap,
            justify=justify,
            padx=8, pady=4
        ).pack(anchor=side, padx=8)

        if ts:
            tk.Label(
                container,
                text=f"[{ts}]",
                font=("Consolas", 8),
                fg=text_color,
                bg="#212121"
            ).pack(anchor=side, padx=8, pady=(0,4))

        self.canvas.update_idletasks()
        self.canvas.yview_moveto(1.0)



    def send_message(self, event=None):
        message = self.entry.get().strip()
        self.entry.delete(0, tk.END)

        if not message:
            return

        if message == "!disconnect":
            payload = self.create_json_payload(self.CLIENT_NAME, "disconnect", "")
            self.sock.send(payload.encode())
            self.sock.close()
            self.root.quit()
            os._exit(0)
            return

        if message.startswith("!change "):
            new_name = message.split(" ", 1)[1]
            if new_name:
                self.CLIENT_NAME = new_name
                self.print_message(f"[CLIENT] Changed name to {new_name}.", server=True)
            return

        if message.startswith("!kill "):
            password = message.split(" ", 1)[1]
            payload = self.create_json_payload(self.CLIENT_NAME, "kill_server", password)
            self.sock.send(payload.encode())
            return

        payload = self.create_json_payload(self.CLIENT_NAME, "message", message)
        self.sock.send(payload.encode())

    def create_json_payload(self, name, msg_type, payload):
        return json.dumps({
            "name": name,
            "type": msg_type,
            "payload": payload,
        })

    def heartbeat_sender(self):
        while self.running:
            time.sleep(1)
            payload = self.create_json_payload(self.CLIENT_NAME, "heartbeat", "")
            try:
                self.sock.send(payload.encode())
            except:
                continue

    def listen_for_messages(self):
        while self.running:
            time.sleep(0.1)

            try:
                msg = self.sock.receive()
                if not msg:
                    continue
                
                msg_json = json.loads(msg.decode().strip())
                name = msg_json.get("name")
                msg_type = msg_json.get("type")
                timestamp = msg_json.get("timestamp", datetime.now().strftime("%I:%M %p"))
                payload = msg_json.get("payload")

                if msg_type == "terminate_connection":
                    self.print_message("[CLIENT] Server disconnected you!", server=True)
                    self.sock.close()
                    self.root.quit()
                    time.sleep(3)
                    os._exit(0)
                    return

                elif msg_type == "terminate_afk":
                    self.print_message("[CLIENT] You were AFK too long!", server=True)
                    self.sock.close()
                    self.root.quit()
                    time.sleep(3)
                    os._exit(0)
                    return

                else:
                    formatted = f"{name} [{timestamp}]: {payload}"
                    self.print_message(formatted)

            except Exception as e:
                continue

    def on_close(self):
        try:
            payload = self.create_json_payload(self.CLIENT_NAME, "disconnect", "")
            self.sock.send(payload.encode())
        except:
            pass
        self.running = False
        self.sock.close()
        self.root.quit()


class InitWindow:
    def __init__(self):
        self.window = tk.Tk()
        self.setup_ui()
        self.window.mainloop()

    def setup_ui(self):
        self.window.configure(bg='#1e1e1e')
        self.window.title("Connect to Chat")
        self.window.minsize(300, 180)
        self.window.grid_columnconfigure(0, weight=0, pad=10)
        self.window.grid_columnconfigure(1, weight=0, pad=10)

        lbl_fg = '#B0E0E6'
        entry_bg = "#404040"
        entry_fg = '#C0C0C0'
        font = ('Consolas', 11)

        tk.Label(self.window, text="Your Name:", fg=lbl_fg, bg='#1e1e1e', font=font)\
            .grid(row=0, column=0, sticky='e', pady=(20, 5))
        self.name_entry = tk.Entry(
            self.window,
            bg=entry_bg, fg=entry_fg,
            insertbackground=lbl_fg,
            relief=tk.FLAT, borderwidth=1,
            width=20,
            font=font
        )
        self.name_entry.grid(row=0, column=1, sticky='w', pady=(20, 5))

        tk.Label(self.window, text="Server IP:", fg=lbl_fg, bg='#1e1e1e', font=font)\
            .grid(row=1, column=0, sticky='e', pady=5)
        self.ip_entry = tk.Entry(
            self.window,
            bg=entry_bg, fg=entry_fg,
            insertbackground=lbl_fg,
            relief=tk.FLAT, borderwidth=1,
            width=20,
            font=font
        )
        self.ip_entry.insert(0, "127.0.0.1")
        self.ip_entry.grid(row=1, column=1, sticky='w', pady=5)

        tk.Label(self.window, text="Your Port:", fg=lbl_fg, bg='#1e1e1e', font=font)\
            .grid(row=2, column=0, sticky='e', pady=5)
        self.port_entry = tk.Entry(
            self.window,
            bg=entry_bg, fg=entry_fg,
            insertbackground=lbl_fg,
            relief=tk.FLAT, borderwidth=1,
            width=20,
            font=font
        )
        self.port_entry.insert(0, "50000")
        self.port_entry.grid(row=2, column=1, sticky='w', pady=5)

        btn_fg = '#212121'
        btn_bg = '#B0E0E6'
        self.connect_btn = tk.Button(
            self.window,
            text="Connect",
            command=self.connect,
            bg=btn_bg, fg=btn_fg,
            activebackground='#90CDF4',
            activeforeground=btn_fg,
            relief=tk.FLAT, borderwidth=0,
            font=('Consolas', 12, 'bold')
        )
        self.connect_btn.grid(row=3, column=0, columnspan=2,
                              pady=(15, 20), ipadx=10, ipady=3)

    def connect(self):
        name = self.name_entry.get().strip()
        ip_port = self.ip_entry.get().strip()
        port = self.port_entry.get().strip()

        if not name:
            messagebox.showerror("Missing Name", "Please enter your name.")
            return
        try:
            port = int(port)
        except ValueError:
            messagebox.showerror("Invalid Port", "Port must be a number.")
            return

        # --- Domain/IP:PORT resolution ---
        import socket
        if ':' in ip_port:
            ip, dest_port = ip_port.rsplit(':', 1)
            try:
                dest_port = int(dest_port)
            except ValueError:
                messagebox.showerror("Invalid Port", f"Port in server address must be a number: {dest_port}")
                return
        else:
            ip = ip_port
            dest_port = 42234  # Default DEST_PORT
        try:
            resolved_ip = socket.gethostbyname(ip or "127.0.0.1")
        except Exception as e:
            messagebox.showerror("Invalid Server Address", f"Could not resolve address: {ip}\n{e}")
            return

        self.window.destroy()
        root = tk.Tk()
        ChatClientGUI(root, name, resolved_ip, int(port), dest_port)
        root.mainloop()


if __name__ == "__main__":
    InitWindow()
