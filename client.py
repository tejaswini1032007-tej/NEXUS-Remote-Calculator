import socket
import threading
import json
import queue
import customtkinter as ctk
from cryptography.fernet import Fernet, InvalidToken

# =====================================================
# NEXUS REMOTE CALCULATOR - CLIENT
# Compatible with the supplied server.py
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

client_socket = None
socket_lock = threading.Lock()
receive_buffer = b""
events = queue.Queue()
connected = False
closing = False


def log(message):
    events.put(("log", message))


def receive_line(sock):
    """Read one newline-terminated encrypted response."""
    global receive_buffer

    while b"\n" not in receive_buffer:
        chunk = sock.recv(4096)
        if not chunk:
            raise ConnectionError("Server closed the connection.")
        receive_buffer += chunk

    line, receive_buffer = receive_buffer.split(b"\n", 1)
    return line


def set_connection_state(is_connected, message):
    global connected
    connected = is_connected
    status_label.configure(
        text="● CONNECTED" if is_connected else "● DISCONNECTED",
        text_color=GREEN if is_connected else RED
    )
    connection_button.configure(
        text="DISCONNECT" if is_connected else "CONNECT TO SERVER",
        state="normal"
    )
    calculate_buttons_state("normal" if is_connected else "disabled")
    latest_label.configure(text=message)


def calculate_buttons_state(state):
    for button in operation_buttons:
        button.configure(state=state)


def connect_to_server():
    if connected:
        disconnect_from_server()
        return

    connection_button.configure(state="disabled", text="CONNECTING...")
    latest_label.configure(text=f"Connecting to {HOST}:{PORT}...")
    threading.Thread(target=connect_worker, daemon=True).start()


def connect_worker():
    global client_socket, receive_buffer

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(6)

    try:
        sock.connect((HOST, PORT))
        sock.settimeout(8)
        with socket_lock:
            client_socket = sock
            receive_buffer = b""
        events.put(("connected", f"Connected to {HOST}:{PORT}"))
        log(f"Connected to server at {HOST}:{PORT}")
    except Exception as error:
        try:
            sock.close()
        except OSError:
            pass
        events.put(("connect_error", str(error)))


def disconnect_from_server():
    global client_socket, receive_buffer, connected

    with socket_lock:
        sock = client_socket
        client_socket = None
        receive_buffer = b""
        connected = False

    if sock is not None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass

    set_connection_state(False, "Disconnected from server")
    log("Disconnected from server")


def send_calculation(operation):
    if not connected or client_socket is None:
        latest_label.configure(text="Connect to the server first.")
        return

    try:
        num1 = float(number1_entry.get().strip())
        num2 = float(number2_entry.get().strip())
    except ValueError:
        result_value.configure(text="Enter valid numbers", text_color=RED)
        latest_label.configure(text="Both input fields must contain numbers.")
        return

    for button in operation_buttons:
        button.configure(state="disabled")
    latest_label.configure(text=f"Sending {operation.lower()} request...")
    result_value.configure(text="Calculating...", text_color=BLUE)

    threading.Thread(
        target=calculation_worker,
        args=(num1, num2, operation),
        daemon=True
    ).start()


def calculation_worker(num1, num2, operation):
    global client_socket, receive_buffer, connected

    request = {
        "num1": num1,
        "num2": num2,
        "operation": operation
    }

    try:
        with socket_lock:
            sock = client_socket
            if sock is None:
                raise ConnectionError("Not connected to the server.")

            encrypted_request = cipher.encrypt(
                json.dumps(request).encode("utf-8")
            )
            sock.sendall(encrypted_request + b"\n")

            encrypted_response = receive_line(sock)
            decrypted_response = cipher.decrypt(encrypted_response)
            response = json.loads(decrypted_response.decode("utf-8"))

        if response.get("success"):
            events.put(("result", str(response["result"]), request))
        else:
            events.put(("request_error", response.get("error", "Unknown server error")))

    except (OSError, ConnectionError, InvalidToken, json.JSONDecodeError) as error:
        with socket_lock:
            sock = client_socket
            client_socket = None
            receive_buffer = b""
            connected = False

        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        events.put(("connection_lost", str(error)))

    except Exception as error:
        events.put(("request_error", str(error)))


def clear_fields():
    number1_entry.delete(0, "end")
    number2_entry.delete(0, "end")
    result_value.configure(text="—", text_color=WHITE)
    latest_label.configure(text="Enter two numbers and select an operation.")


def append_log(message):
    activity_box.configure(state="normal")
    activity_box.insert("end", f"• {message}\n")
    activity_box.see("end")
    activity_box.configure(state="disabled")


def process_events():
    try:
        while True:
            event = events.get_nowait()
            kind = event[0]

            if kind == "log":
                append_log(event[1])

            elif kind == "connected":
                set_connection_state(True, event[1])

            elif kind == "connect_error":
                set_connection_state(False, "Connection failed")
                latest_label.configure(text=f"Could not connect: {event[1]}")
                append_log(f"Connection failed: {event[1]}")

            elif kind == "result":
                value, request = event[1], event[2]
                result_value.configure(text=value, text_color=GREEN)
                latest_label.configure(
                    text=f"{request['num1']} {request['operation']} {request['num2']} = {value}"
                )
                append_log(
                    f"{request['operation']}: {request['num1']} and "
                    f"{request['num2']} → {value}"
                )
                calculate_buttons_state("normal" if connected else "disabled")

            elif kind == "request_error":
                result_value.configure(text="Error", text_color=RED)
                latest_label.configure(text=event[1])
                append_log(f"Calculation error: {event[1]}")
                calculate_buttons_state("normal" if connected else "disabled")

            elif kind == "connection_lost":
                set_connection_state(False, "Connection lost")
                latest_label.configure(text=f"Connection lost: {event[1]}")
                append_log(f"Connection lost: {event[1]}")

    except queue.Empty:
        pass

    if not closing:
        root.after(100, process_events)


def on_close():
    global closing, client_socket, connected

    closing = True
    with socket_lock:
        sock = client_socket
        client_socket = None
        connected = False

    if sock is not None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass

    root.destroy()


# =====================================================
# CLIENT GUI
# =====================================================

root = ctk.CTk()
root.title("NEXUS | Remote Calculator")
root.geometry("760x820")
root.minsize(650, 650)
root.configure(fg_color=BG)
root.protocol("WM_DELETE_WINDOW", on_close)

# Header
header = ctk.CTkFrame(root, fg_color="transparent")
header.pack(fill="x", padx=28, pady=(22, 8))

ctk.CTkLabel(
    header, text="NEXUS",
    font=("Segoe UI", 32, "bold"), text_color=WHITE
).pack(anchor="w")

ctk.CTkLabel(
    header, text="REMOTE CALCULATOR  /  CLIENT CONSOLE",
    font=("Segoe UI", 11, "bold"), text_color=MUTED
).pack(anchor="w", pady=(3, 0))

# Connection card
connection_card = ctk.CTkFrame(
    root, fg_color=CARD, corner_radius=18,
    border_width=1, border_color=BORDER
)
connection_card.pack(fill="x", padx=28, pady=12)

connection_top = ctk.CTkFrame(connection_card, fg_color="transparent")
connection_top.pack(fill="x", padx=20, pady=(16, 8))

ctk.CTkLabel(
    connection_top, text="SERVER CONNECTION",
    font=("Segoe UI", 13, "bold"), text_color=MUTED
).pack(side="left")

status_label = ctk.CTkLabel(
    connection_top, text="● DISCONNECTED",
    font=("Segoe UI", 15, "bold"), text_color=RED
)
status_label.pack(side="right")

connection_info = ctk.CTkFrame(connection_card, fg_color="transparent")
connection_info.pack(fill="x", padx=18, pady=(4, 16))

for title, value in [("SERVER IP", HOST), ("PORT", str(PORT)), ("PROTOCOL", "TCP"), ("ENCRYPTION", "FERNET")]:
    cell = ctk.CTkFrame(connection_info, fg_color=INNER, corner_radius=10)
    cell.pack(side="left", fill="x", expand=True, padx=4)
    ctk.CTkLabel(
        cell, text=title, font=("Segoe UI", 10, "bold"), text_color=MUTED
    ).pack(pady=(10, 2))
    ctk.CTkLabel(
        cell, text=value, font=("Segoe UI", 14, "bold"), text_color=WHITE
    ).pack(pady=(0, 10))

connection_button = ctk.CTkButton(
    connection_card, text="CONNECT TO SERVER",
    height=42, corner_radius=10, fg_color=BLUE,
    hover_color="#2873D8", font=("Segoe UI", 13, "bold"),
    command=connect_to_server
)
connection_button.pack(fill="x", padx=22, pady=(0, 18))

# Calculator card
calculator_card = ctk.CTkFrame(
    root, fg_color=CARD, corner_radius=18,
    border_width=1, border_color=BORDER
)
calculator_card.pack(fill="x", padx=28, pady=10)

ctk.CTkLabel(
    calculator_card, text="CALCULATION WORKSPACE",
    font=("Segoe UI", 14, "bold"), text_color=MUTED
).pack(anchor="w", padx=22, pady=(18, 12))

inputs_frame = ctk.CTkFrame(calculator_card, fg_color="transparent")
inputs_frame.pack(fill="x", padx=18, pady=4)

number1_entry = ctk.CTkEntry(
    inputs_frame, placeholder_text="Enter first number",
    height=48, font=("Segoe UI", 15), corner_radius=10
)
number1_entry.pack(side="left", fill="x", expand=True, padx=5)

number2_entry = ctk.CTkEntry(
    inputs_frame, placeholder_text="Enter second number",
    height=48, font=("Segoe UI", 15), corner_radius=10
)
number2_entry.pack(side="left", fill="x", expand=True, padx=5)

operation_frame = ctk.CTkFrame(calculator_card, fg_color="transparent")
operation_frame.pack(fill="x", padx=18, pady=(12, 18))

operation_buttons = []
for operation, symbol in [
    ("Addition", "+"),
    ("Subtraction", "−"),
    ("Multiplication", "×"),
    ("Division", "÷")
]:
    button = ctk.CTkButton(
        operation_frame,
        text=f"{symbol}   {operation.upper()}",
        height=45, corner_radius=10,
        fg_color=INNER, hover_color="#2A3B58",
        text_color=WHITE, font=("Segoe UI", 12, "bold"),
        state="disabled",
        command=lambda op=operation: send_calculation(op)
    )
    button.pack(side="left", fill="x", expand=True, padx=5)
    operation_buttons.append(button)

# Result card
result_card = ctk.CTkFrame(
    root, fg_color=CARD, corner_radius=18,
    border_width=1, border_color=BORDER
)
result_card.pack(fill="x", padx=28, pady=10)

ctk.CTkLabel(
    result_card, text="CALCULATION RESULT",
    font=("Segoe UI", 12, "bold"), text_color=MUTED
).pack(anchor="w", padx=22, pady=(14, 2))

result_value = ctk.CTkLabel(
    result_card, text="—",
    font=("Segoe UI", 32, "bold"), text_color=WHITE
)
result_value.pack(pady=(0, 2))

latest_label = ctk.CTkLabel(
    result_card,
    text="Connect to the server to begin.",
    font=("Segoe UI", 11), text_color=MUTED
)
latest_label.pack(pady=(0, 12))

clear_button = ctk.CTkButton(
    result_card, text="CLEAR INPUTS",
    height=32, width=140, corner_radius=8,
    fg_color=INNER, hover_color="#2A3B58",
    command=clear_fields
)
clear_button.pack(pady=(0, 14))

# Client activity log
activity_card = ctk.CTkFrame(
    root, fg_color=CARD, corner_radius=18,
    border_width=1, border_color=BORDER
)
activity_card.pack(fill="both", expand=True, padx=28, pady=(8, 20))

ctk.CTkLabel(
    activity_card, text="CLIENT ACTIVITY LOG",
    font=("Segoe UI", 14, "bold"), text_color=WHITE
).pack(anchor="w", padx=18, pady=(14, 8))

activity_box = ctk.CTkTextbox(
    activity_card, fg_color="#07111F",
    text_color="#D8E5F5", corner_radius=10,
    font=("Consolas", 11), wrap="word"
)
activity_box.pack(fill="both", expand=True, padx=14, pady=(0, 14))
activity_box.insert("end", "• Client console ready.\n")
activity_box.insert("end", f"• Server target: {HOST}:{PORT}\n")
activity_box.insert("end", "• Encryption: Fernet\n")
activity_box.configure(state="disabled")

process_events()
root.mainloop()
