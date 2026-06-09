import re
import os
import requests
import tkinter as tk
from tkinter import messagebox, scrolledtext

def extract_urls_by_format(text, file_format):
    # Ensure format starts with a dot
    if not file_format.startswith("."):
        file_format = "." + file_format
    ext = re.escape(file_format)
    pattern = rf'https?://[^\s\'"]+?{ext}'
    return re.findall(pattern, text)

def replace_base(url, old_base, new_base):
    return url.replace(old_base, new_base)

def download_file(url, base_folder, new_base):
    try:
        filename = url.split("/")[-1]

        # Build subfolder path from URL path (excluding domain)
        # e.g. new_base = "https://cdn.example.com"
        # url = "https://cdn.example.com/audio/2024/sound.ogg"
        # relative = "/audio/2024/sound.ogg" -> subfolder = "audio/2024"
        if new_base and url.startswith(new_base):
            relative_path = url[len(new_base):].lstrip("/")
        else:
            # fallback: use full path after domain
            parts = url.split("/", 3)
            relative_path = parts[3] if len(parts) > 3 else filename

        subfolder_parts = relative_path.split("/")[:-1]  # remove filename
        subfolder = os.path.join(base_folder, *subfolder_parts) if subfolder_parts else base_folder

        os.makedirs(subfolder, exist_ok=True)
        path = os.path.join(subfolder, filename)

        r = requests.get(url, timeout=10)
        r.raise_for_status()

        with open(path, "wb") as f:
            f.write(r.content)

        display_path = os.path.join(*subfolder_parts, filename) if subfolder_parts else filename
        return f"OK: {display_path}"
    except Exception as e:
        return f"ERROR: {url} -> {e}"

def run():
    text = text_area.get("1.0", tk.END)

    file_format = format_entry.get().strip()
    old_base = old_entry.get().strip()
    new_base = new_entry.get().strip()
    folder = folder_entry.get().strip()

    if not file_format:
        messagebox.showerror("Xato", "Fayl formatini kiriting (masalan: .png, .webm, .ogg)")
        return

    if not folder:
        messagebox.showerror("Xato", "Folder nomini kiriting")
        return

    os.makedirs(folder, exist_ok=True)

    urls = extract_urls_by_format(text, file_format)

    if not urls:
        messagebox.showinfo("Natija", f"Hech qanday {file_format} topilmadi")
        return

    result_box.delete("1.0", tk.END)
    result_box.insert(tk.END, f"Topildi: {len(urls)} ta {file_format} fayl\n\n")

    for url in urls:
        new_url = replace_base(url, old_base, new_base) if old_base else url
        result = download_file(new_url, folder, new_base if new_base else old_base)
        result_box.insert(tk.END, result + "\n")
        result_box.see(tk.END)
        root.update_idletasks()

    result_box.insert(tk.END, "\nTUGADI ✅")

# ---------------- UI ----------------

root = tk.Tk()
root.title("File Downloader")
root.geometry("800x650")

tk.Label(root, text="Console Log (URL lar mavjud matn):").pack(anchor="w", padx=10)
text_area = scrolledtext.ScrolledText(root, height=10)
text_area.pack(fill="both", padx=10)

# Format input — yangi qo'shildi
frame_fmt = tk.Frame(root)
frame_fmt.pack(fill="x", padx=10, pady=(6, 0))
tk.Label(frame_fmt, text="Fayl formati (masalan: .png  .webm  .ogg  .wav  .json):", anchor="w").pack(side="left")
format_entry = tk.Entry(frame_fmt, width=15)
format_entry.insert(0, ".webm")
format_entry.pack(side="left", padx=(6, 0))

tk.Label(root, text="Old Base URL:").pack(anchor="w", padx=10, pady=(6, 0))
old_entry = tk.Entry(root, width=90)
old_entry.pack(padx=10)

tk.Label(root, text="New Base URL:").pack(anchor="w", padx=10, pady=(6, 0))
new_entry = tk.Entry(root, width=90)
new_entry.pack(padx=10)

tk.Label(root, text="Asosiy Folder nomi:").pack(anchor="w", padx=10, pady=(6, 0))
folder_entry = tk.Entry(root, width=40)
folder_entry.pack(padx=10, anchor="w")

tk.Button(root, text="⬇  DOWNLOAD", command=run, bg="#2e7d32", fg="white",
          font=("Arial", 11, "bold"), padx=20, pady=6).pack(pady=12)

tk.Label(root, text="Natija:").pack(anchor="w", padx=10)
result_box = scrolledtext.ScrolledText(root, height=12)
result_box.pack(fill="both", padx=10, pady=(0, 10))

root.mainloop()