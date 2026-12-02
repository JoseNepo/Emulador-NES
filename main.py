import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk


def criar_janela():
    janela = ctk.CTk()
    janela.title("Emulador NES")
    janela.geometry("512x480")
    janela.configure(fg_color="#101010")

    barra = tk.Menu(janela, tearoff=False)
    janela.configure(menu=barra)

    def adicionar_menu(titulo):
        menu = tk.Menu(barra, tearoff=False)
        barra.add_cascade(label=titulo, menu=menu)
        return menu

    arquivo = adicionar_menu("Arquivo")
    arquivo.add_command(label="Abrir ROM…", state=tk.DISABLED)
    arquivo.add_separator()
    arquivo.add_command(label="Sair", command=janela.destroy)

    video = adicionar_menu("Vídeo")
    for escala in (1, 2, 3):
        tamanho = f"{256 * escala}x{240 * escala}"
        video.add_command(
            label=f"Tamanho {escala}×",
            command=lambda tamanho=tamanho: janela.geometry(tamanho),
        )

    som = adicionar_menu("Som")
    som.add_command(label="Volume", state=tk.DISABLED)

    opcoes = adicionar_menu("Opções")
    opcoes.add_command(label="Configurar controles…", state=tk.DISABLED)

    ajuda = adicionar_menu("Ajuda")
    ajuda.add_command(
        label="Sobre o emulador",
        command=lambda: messagebox.showinfo(
            "Sobre o emulador",
            "Emulador de NES em desenvolvimento, feito em Python com CustomTkinter.",
            parent=janela,
        ),
    )
    return janela


if __name__ == "__main__":
    criar_janela().mainloop()
