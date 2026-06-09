import json
import os
import re
import requests
import tkinter as tk
from tkinter import filedialog, messagebox


class MediaExtractor:

    def __init__(self, root):

        self.root = root
        self.root.title("JSON Media Downloader")
        self.root.geometry("700x400")

        self.json_file = ""
        self.save_folder = ""

        # JSON
        tk.Label(root, text="Select JSON File").pack(pady=5)

        self.json_label = tk.Label(root, text="No file selected", fg="blue")
        self.json_label.pack()

        tk.Button(
            root,
            text="Choose JSON",
            command=self.choose_json
        ).pack(pady=5)

        # Base URL
        tk.Label(root, text="Base URL").pack(pady=5)

        self.base_url = tk.Entry(root, width=70)
        self.base_url.pack()

        self.base_url.insert(0, "https://example.com/")

        # Save folder
        tk.Label(root, text="Save Folder").pack(pady=5)

        self.folder_label = tk.Label(root, text="No folder selected", fg="green")
        self.folder_label.pack()

        tk.Button(
            root,
            text="Choose Folder",
            command=self.choose_folder
        ).pack(pady=5)

        # Start
        tk.Button(
            root,
            text="START",
            bg="green",
            fg="white",
            font=("Arial", 14, "bold"),
            command=self.start
        ).pack(pady=20)

    def choose_json(self):

        path = filedialog.askopenfilename(
            filetypes=[
                ("Supported files", "*.json *.js *.txt"),
                ("All files", "*.*")
            ]
        )


        if path:
            self.json_file = path
            self.json_label.config(text=path)

    def choose_folder(self):

        folder = filedialog.askdirectory()

        if folder:
            self.save_folder = folder
            self.folder_label.config(text=folder)

    def extract_paths(self, text):

        # png jpg webm mp3 wav ogg
        pattern = r'[\w\-\/]+\.(png|jpg|jpeg|webp|gif|webm|mp3|wav|ogg)'

        matches = re.finditer(pattern, text, re.IGNORECASE)

        files = []

        for match in matches:

            path = match.group(0)

            if path not in files:
                files.append(path)

        return files

    def download_file(self, url, local_path):

        try:

            os.makedirs(os.path.dirname(local_path), exist_ok=True)

            response = requests.get(url, stream=True)

            if response.status_code == 200:

                with open(local_path, "wb") as f:

                    for chunk in response.iter_content(1024):
                        f.write(chunk)

                print("DOWNLOADED:", local_path)

            else:
                print("FAILED:", url)

        except Exception as e:
            print("ERROR:", e)

    def start(self):

        if not self.json_file:
            messagebox.showerror("ERROR", "Choose JSON file")
            return

        if not self.save_folder:
            messagebox.showerror("ERROR", "Choose save folder")
            return

        base_url = self.base_url.get().strip()

        if not base_url:
            messagebox.showerror("ERROR", "Enter Base URL")
            return

        try:

            with open(self.json_file, "r", encoding="utf-8") as f:
                content = f.read()

            files = self.extract_paths(content)

            print(f"FOUND {len(files)} FILES")

            for file_path in files:

                file_url = base_url.rstrip("/") + "/" + file_path

                local_path = os.path.join(
                    self.save_folder,
                    file_path.replace("/", os.sep)
                )

                print("DOWNLOADING:", file_url)

                self.download_file(file_url, local_path)

            messagebox.showinfo(
                "DONE",
                f"{len(files)} files downloaded successfully!"
            )

        except Exception as e:
            messagebox.showerror("ERROR", str(e))


if __name__ == "__main__":

    root = tk.Tk()

    app = MediaExtractor(root)

    root.mainloop()