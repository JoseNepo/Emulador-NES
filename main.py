import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from cartridge import carregar_rom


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
    cpu = None
    caminho_log = Path(__file__).with_name("nestest.log")
    painel = tk.StringVar()
    leitura = tk.Label(janela, textvariable=painel, bg="#101010", fg="white",
                       justify="left", font=("Consolas", 11))

    def mostrar_cpu(instrucao):
        painel.set(f"{instrucao}\nPC {cpu.pc:04X}   SP {cpu.sp:02X}\n"
                   f"A {cpu.a:02X}   X {cpu.x:02X}   Y {cpu.y:02X}   P {cpu.status:02X}")

    def avancar(event=None):
        if cpu is None:
            return
        try:
            with caminho_log.open("a", encoding="utf-8", newline="\n", buffering=1) as log:
                mostrar_cpu(cpu.step(log))
        except (OSError, ValueError) as erro:
            mostrar_cpu(str(erro))

    def abrir_rom():
        nonlocal cpu
        caminho = filedialog.askopenfilename(
            parent=janela, title="Abrir ROM de NES",
            filetypes=[("ROM de NES", "*.nes"), ("Todos os arquivos", "*.*")],
        )
        if not caminho:
            return
        try:
            nova_cpu = carregar_rom(caminho)
            caminho_log.write_text("", encoding="utf-8")
            cpu = nova_cpu
        except (OSError, ValueError) as erro:
            messagebox.showerror("Erro ao abrir ROM", str(erro), parent=janela)
            return
        janela.title(f"Emulador NES — {Path(caminho).name}")
        mostrar_cpu("ROM pronta · F7 para avançar")
        leitura.pack(padx=8, pady=8, anchor="nw")
        arquivo.entryconfigure("Executar instrução", state=tk.NORMAL)

    arquivo.add_command(label="Abrir ROM…", command=abrir_rom)
    arquivo.add_command(label="Executar instrução", accelerator="F7",
                        command=avancar, state=tk.DISABLED)
    janela.bind("<F7>", avancar)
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
