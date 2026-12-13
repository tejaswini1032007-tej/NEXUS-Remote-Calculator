
import socket
import threading
import json
import queue
import customtkinter as ctk
from cryptography.fernet import Fernet

# =====================================================
# NEXUS REMOTE CALCULATOR - SERVER
# =====================================================

HOST = "127.0.0.1"
PORT = 5000

KEY = b"ZInrD6sJm0vTkY6VQovwJSdtg-ANeHTnnNlNN1AYcA0="
cipher = Fernet(KEY)

BG = "#0B1120"
CARD = "#151F32"
INNER = "#1D2A40"
BORDER = "#263650"
BLUE = "#3987F6"
GREEN = "#22C58B"
RED = "#F05B68"
WHITE = "#F4F7FC"
MUTED = "#94A3B8"

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# =====================================================
# SERVER VARIABLES
# =====================================================

server_socket = None
server_running = False
request_count = 0

events = queue.Queue()
client_sockets = set()
clients_lock = threading.Lock()


def log(message):
    events.put(("log", message))


# =====================================================
# CALCULATION FUNCTION
# =====================================================

def calculate(data):

    a = float(data["num1"])
    b = float(data["num2"])
    operation = data["operation"]

    if operation == "Addition":
        return a + b

    elif operation == "Subtraction":
        return a - b

    elif operation == "Multiplication":
        return a * b

    elif operation == "Division":

        if b == 0:
            raise ZeroDivisionError("Cannot divide by zero")

        return a / b

    else:
        raise ValueError("Invalid operation")


# =====================================================
# CLIENT HANDLER
# =====================================================

def handle_client(conn, address):

    global request_count

    with clients_lock:
        client_sockets.add(conn)

    log(f"Client connected: {address[0]}:{address[1]}")

    buffer = b""

    try:

        while server_running:

            chunk = conn.recv(4096)

            if not chunk:
                break

            buffer += chunk

            while b"\n" in buffer:

                encrypted_message, buffer = buffer.split(b"\n", 1)

                if not encrypted_message:
                    continue

                try:

                    log("Encrypted request received")

                    decrypted = cipher.decrypt(encrypted_message)

                    data = json.loads(decrypted.decode("utf-8"))

                    log(
                        f"Decrypted: {data['num1']} "
                        f"{data['operation']} {data['num2']}"
                    )

                    result = calculate(data)

                    response = {
                        "success": True,
                        "result": result
                    }

                    log(f"Calculation result: {result}")

                except Exception as error:

                    response = {
                        "success": False,
                        "error": str(error)
                    }

                    log(f"Request error: {error}")

                encrypted_response = cipher.encrypt(
                    json.dumps(response).encode("utf-8")
                )

                conn.sendall(encrypted_response + b"\n")

                request_count += 1

                events.put(("count", request_count))

                log("Encrypted response sent to client")

    except (ConnectionError, OSError) as error:

        if server_running:
            log(f"Communication error: {error}")

    except Exception as error:
        log(f"Client error: {error}")

    finally:

        with clients_lock:
            client_sockets.discard(conn)

        try:
            conn.close()
        except OSError:
            pass

        log("Client disconnected")


# =====================================================
# ACCEPT CLIENT CONNECTIONS
# =====================================================

def accept_clients(sock):

    while server_running:

        try:

            conn, address = sock.accept()

            threading.Thread(
                target=handle_client,
                args=(conn, address),
                daemon=True
            ).start()

        except socket.timeout:
            continue

        except OSError:
            break

        except Exception as error:

            if server_running:
                log(f"Server error: {error}")

            break


# =====================================================
# START SERVER
# =====================================================

def start_server():

    global server_socket, server_running

    if server_running:
        return

    try:

        sock = socket.socket(
            socket.AF_INET,
            socket.SOCK_STREAM
        )

        sock.setsockopt(
            socket.SOL_SOCKET,
            socket.SO_REUSEADDR,
            1
        )

        sock.bind((HOST, PORT))
        sock.listen(5)
        sock.settimeout(1)

        server_socket = sock
        server_running = True

        threading.Thread(
            target=accept_clients,
            args=(sock,),
            daemon=True
        ).start()

        status_label.configure(
            text="● SERVER ONLINE",
            text_color=GREEN
        )

        start_button.configure(
            text="SERVER RUNNING",
            state="disabled"
        )

        stop_button.configure(state="normal")

        log(f"Server started on {HOST}:{PORT}")
        log("Protocol: TCP")
        log("Encryption: Fernet")
        log("Waiting for client connections...")

    except OSError as error:

        server_running = False

        if server_socket:
            try:
                server_socket.close()
            except OSError:
                pass

            server_socket = None

        status_label.configure(
            text="● SERVER ERROR",
            text_color=RED
        )

        log(f"Could not start server: {error}")


# =====================================================
# STOP SERVER
# =====================================================

def stop_server():

    global server_socket, server_running

    if not server_running:
        return

    server_running = False

    if server_socket:

        try:
            server_socket.close()
        except OSError:
            pass

        server_socket = None

    with clients_lock:
        active_clients = list(client_sockets)

    for conn in active_clients:

        try:
            conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

        try:
            conn.close()
        except OSError:
            pass

    status_label.configure(
        text="● SERVER OFFLINE",
        text_color=RED
    )

    start_button.configure(
        text="▶  START SERVER",
        state="normal"
    )

    stop_button.configure(state="disabled")

    log("Server stopped")


# =====================================================
# GUI EVENT PROCESSING
# =====================================================

def process_events():

    while True:

        try:
            event_type, message = events.get_nowait()

        except queue.Empty:
            break

        if event_type == "log":

            log_box.configure(state="normal")

            log_box.insert(
                "end",
                f"• {message}\n"
            )

            log_box.see("end")

            log_box.configure(state="disabled")

            latest_label.configure(
                text=str(message)[:65]
            )

        elif event_type == "count":

            requests_label.configure(
                text=str(message)
            )

    if root.winfo_exists():
        root.after(120, process_events)


# =====================================================
# CLOSE APPLICATION
# =====================================================

def close_app():

    stop_server()
    root.destroy()


# =====================================================
# MAIN WINDOW
# =====================================================

root = ctk.CTk()

root.title("NEXUS | Server Control Center")
root.geometry("760x820")
root.minsize(650, 650)
root.configure(fg_color=BG)


# =====================================================
# HEADER
# =====================================================

header = ctk.CTkFrame(
    root,
    fg_color="transparent"
)

header.pack(
    fill="x",
    padx=25,
    pady=(12, 4)
)

ctk.CTkLabel(
    header,
    text="NEXUS",
    font=("Segoe UI", 27, "bold"),
    text_color=WHITE
).pack(anchor="w")

ctk.CTkLabel(
    header,
    text="SERVER CONTROL CENTER  /  REMOTE CALCULATOR",
    font=("Segoe UI", 10, "bold"),
    text_color=MUTED
).pack(anchor="w")


# =====================================================
# SERVER STATUS
# =====================================================

status_card = ctk.CTkFrame(
    root,
    fg_color=CARD,
    corner_radius=14,
    border_width=1,
    border_color=BORDER
)

status_card.pack(
    fill="x",
    padx=25,
    pady=5
)

status_row = ctk.CTkFrame(
    status_card,
    fg_color="transparent"
)

status_row.pack(
    fill="x",
    padx=17,
    pady=10
)

ctk.CTkLabel(
    status_row,
    text="SERVER STATUS",
    font=("Segoe UI", 10, "bold"),
    text_color=MUTED
).pack(side="left")

status_label = ctk.CTkLabel(
    status_row,
    text="● SERVER OFFLINE",
    font=("Segoe UI", 16, "bold"),
    text_color=RED
)

status_label.pack(side="right")


# =====================================================
# NETWORK CONFIGURATION
# =====================================================

network_card = ctk.CTkFrame(
    root,
    fg_color=CARD,
    corner_radius=14,
    border_width=1,
    border_color=BORDER
)

network_card.pack(
    fill="x",
    padx=25,
    pady=5
)

ctk.CTkLabel(
    network_card,
    text="NETWORK CONFIGURATION",
    font=("Segoe UI", 10, "bold"),
    text_color=MUTED
).pack(
    anchor="w",
    padx=15,
    pady=(8, 4)
)

network_row = ctk.CTkFrame(
    network_card,
    fg_color="transparent"
)

network_row.pack(
    fill="x",
    padx=10,
    pady=(0, 8)
)

network_items = [
    ("IP ADDRESS", HOST),
    ("PORT", str(PORT)),
    ("PROTOCOL", "TCP"),
    ("SECURITY", "FERNET")
]

for heading, value in network_items:

    item = ctk.CTkFrame(
        network_row,
        fg_color=INNER,
        corner_radius=9
    )

    item.pack(
        side="left",
        expand=True,
        fill="x",
        padx=4
    )

    ctk.CTkLabel(
        item,
        text=heading,
        font=("Segoe UI", 9, "bold"),
        text_color=MUTED
    ).pack(pady=(6, 1))

    ctk.CTkLabel(
        item,
        text=value,
        font=("Segoe UI", 12, "bold"),
        text_color=WHITE
    ).pack(pady=(1, 6))


# =====================================================
# STATISTICS
# =====================================================

stats = ctk.CTkFrame(
    root,
    fg_color="transparent"
)

stats.pack(
    fill="x",
    padx=25,
    pady=5
)

# Total requests

request_card = ctk.CTkFrame(
    stats,
    fg_color=CARD,
    corner_radius=12,
    border_width=1,
    border_color=BORDER
)

request_card.pack(
    side="left",
    expand=True,
    fill="x",
    padx=(0, 5)
)

ctk.CTkLabel(
    request_card,
    text="TOTAL REQUESTS",
    font=("Segoe UI", 9, "bold"),
    text_color=MUTED
).pack(pady=(6, 0))

requests_label = ctk.CTkLabel(
    request_card,
    text="0",
    font=("Segoe UI", 22, "bold"),
    text_color=BLUE
)

requests_label.pack(pady=(0, 6))


# Latest activity

latest_card = ctk.CTkFrame(
    stats,
    fg_color=CARD,
    corner_radius=12,
    border_width=1,
    border_color=BORDER
)

latest_card.pack(
    side="left",
    expand=True,
    fill="x",
    padx=(5, 0)
)

ctk.CTkLabel(
    latest_card,
    text="LATEST ACTIVITY",
    font=("Segoe UI", 9, "bold"),
    text_color=MUTED
).pack(pady=(6, 0))

latest_label = ctk.CTkLabel(
    latest_card,
    text="Waiting for activity",
    font=("Segoe UI", 11, "bold"),
    text_color=WHITE
)

latest_label.pack(pady=(2, 6))


# =====================================================
# SERVER CONTROL BUTTONS
# IMPORTANT: THESE COME BEFORE THE ACTIVITY PANEL
# =====================================================

controls = ctk.CTkFrame(
    root,
    fg_color="transparent"
)

controls.pack(
    fill="x",
    padx=25,
    pady=7
)

start_button = ctk.CTkButton(
    controls,
    text="▶  START SERVER",
    height=44,
    corner_radius=11,
    fg_color=BLUE,
    hover_color="#2469CC",
    font=("Segoe UI", 13, "bold"),
    command=start_server
)

start_button.pack(
    side="left",
    expand=True,
    fill="x",
    padx=(0, 6)
)

stop_button = ctk.CTkButton(
    controls,
    text="■  STOP SERVER",
    height=44,
    corner_radius=11,
    fg_color="#9D3542",
    hover_color="#762934",
    font=("Segoe UI", 13, "bold"),
    command=stop_server,
    state="disabled"
)

stop_button.pack(
    side="left",
    expand=True,
    fill="x",
    padx=(6, 0)
)


# =====================================================
# LIVE SERVER ACTIVITY
# THIS PANEL EXPANDS INTO THE REMAINING SPACE
# =====================================================

log_card = ctk.CTkFrame(
    root,
    fg_color=CARD,
    corner_radius=15,
    border_width=1,
    border_color=BORDER
)

log_card.pack(
    fill="both",
    expand=True,
    padx=25,
    pady=(3, 14)
)

ctk.CTkLabel(
    log_card,
    text="LIVE SERVER ACTIVITY",
    font=("Segoe UI", 13, "bold"),
    text_color=WHITE
).pack(
    anchor="w",
    padx=16,
    pady=(11, 6)
)

log_box = ctk.CTkTextbox(
    log_card,
    fg_color="#081321",
    text_color="#B9D4F8",
    corner_radius=10,
    font=("Consolas", 11),
    wrap="word"
)

log_box.pack(
    fill="both",
    expand=True,
    padx=12,
    pady=(0, 12)
)

log_box.configure(state="disabled")


# =====================================================
# RUN APPLICATION
# =====================================================

root.protocol(
    "WM_DELETE_WINDOW",
    close_app
)

root.after(
    120,
    process_events
)

root.mainloop()
