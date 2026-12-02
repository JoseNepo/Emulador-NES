import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from cartridge import carregar_rom
from ppu import RGB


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
    rodando = tk.BooleanVar(value=False)
    depurar_tiles = tk.BooleanVar(value=False)
    tela = tk.Label(janela, bg="#101010", borderwidth=0)
    tela.pack(fill="both", expand=True)
    tarefa = None

    def desenhar():
        if cpu is None:
            return
        ppu = cpu.memory.ppu
        pixels = ppu.patterns() if depurar_tiles.get() else ppu.framebuffer
        altura = len(pixels) // 256
        canais = [bytes(pixels).translate(RGB[i::3] + bytes(192)) for i in range(3)]
        rgb = bytearray(len(pixels) * 3)
        for i, canal in enumerate(canais):
            rgb[i::3] = canal
        imagem = tk.PhotoImage(data=f"P6\n256 {altura}\n255\n".encode() + rgb, format="PPM")
        escala = max(1, min(tela.winfo_width() // 256, tela.winfo_height() // altura))
        tela.imagem = imagem.zoom(escala)
        tela.configure(image=tela.imagem)

    tela.bind("<Configure>", lambda event: desenhar())

    def executar_quadro():
        nonlocal tarefa
        tarefa = None
        if cpu is None or not rodando.get():
            return
        quadro = cpu.memory.ppu.frame
        try:
            while cpu.memory.ppu.frame == quadro:
                cpu.step()
        except ValueError as erro:
            rodando.set(False)
            mostrar_cpu(str(erro))
            return
        desenhar()
        tarefa = janela.after(1, executar_quadro)

    def alternar_execucao():
        nonlocal tarefa
        if tarefa is not None:
            janela.after_cancel(tarefa)
            tarefa = None
        if rodando.get():
            leitura.pack_forget()
            executar_quadro()
        else:
            leitura.pack(side="bottom")
    caminho_log = Path(__file__).with_name("nestest.log")
    painel = tk.StringVar()
    leitura = tk.Label(janela, textvariable=painel, bg="#101010", fg="white",
                       justify="left", font=("Consolas", 11))

    def mostrar_cpu(instrucao):
        painel.set(f"{instrucao}\nPC {cpu.pc:04X}   SP {cpu.sp:02X}\n"
                   f"A {cpu.a:02X}   X {cpu.x:02X}   Y {cpu.y:02X}   P {cpu.status:02X}")

    def avancar(event=None):
        if cpu is None or rodando.get():
            return
        try:
            with caminho_log.open("a", encoding="utf-8", newline="\n", buffering=1) as log:
                mostrar_cpu(cpu.step(log))
            desenhar()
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
        rodando.set(False)
        alternar_execucao()
        mostrar_cpu("ROM pronta · F7 para avançar")
        leitura.pack(padx=8, pady=8, anchor="nw")
        arquivo.entryconfigure("Executar instrução", state=tk.NORMAL)
        arquivo.entryconfigure("Executar continuamente", state=tk.NORMAL)
        desenhar()

    arquivo.add_command(label="Abrir ROM…", command=abrir_rom)
    arquivo.add_command(label="Executar instrução", accelerator="F7",
                        command=avancar, state=tk.DISABLED)
    janela.bind("<F7>", avancar)
    arquivo.add_checkbutton(label="Executar continuamente", variable=rodando,
                            command=alternar_execucao, state=tk.DISABLED)
    arquivo.add_separator()
    arquivo.add_command(label="Sair", command=janela.destroy)

    video = adicionar_menu("Vídeo")
    video.add_checkbutton(label="Exibir tiles da CHR", variable=depurar_tiles, command=desenhar)
    video.add_separator()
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
