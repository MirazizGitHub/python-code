import os
import requests
import tkinter as tk
from tkinter import messagebox

# upload papka yaratib qo'yamiz
UPLOAD_FOLDER = "upload"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def download_file():
    base_url = entry_domain.get().strip()
    file_name = entry_file.get().strip()

    if not base_url or not file_name:
        messagebox.showerror("Xato", "Ikkala inputni ham to‘ldiring!")
        return

    # URL yasash
    if not base_url.startswith("http"):
        base_url = "https://" + base_url

    url = base_url.rstrip("/") + "/" + file_name

    try:
        response = requests.get(url, stream=True, timeout=10)
        response.raise_for_status()

        save_path = os.path.join(UPLOAD_FOLDER, file_name)

        with open(save_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)

        messagebox.showinfo("Muvaffaqiyat", f"Yuklandi:\n{save_path}")

    except Exception as e:
        messagebox.showerror("Xato", f"Yuklab bo‘lmadi:\n{e}")


# GUI
root = tk.Tk()
root.title("File Downloader")
root.geometry("400x200")

tk.Label(root, text="Domen (URL):").pack(pady=5)
entry_domain = tk.Entry(root, width=50)
entry_domain.pack()

tk.Label(root, text="Fayl nomi (rasm yoki fayl):").pack(pady=5)
entry_file = tk.Entry(root, width=50)
entry_file.pack()

tk.Button(root, text="Yuklab olish", command=download_file, bg="green", fg="white").pack(pady=20)

root.mainloop()