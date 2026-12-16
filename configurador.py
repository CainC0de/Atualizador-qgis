"""Configurações do plugin. Pode ser distribuído como executável independente."""
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from fontes import CONFIG, ROTULOS, TABELAS, carregar, salvar, fontes


def principal():
    janela = tk.Tk()
    janela.title("Configurações do plugin")
    janela.configure(bg="#f2f6f7")
    janela.minsize(700, 415)
    janela.columnconfigure(0, weight=1)
    ico = Path(__file__).with_name("atualizer.ico")
    if ico.exists():
        janela.iconbitmap(str(ico))
    try:
        dados = carregar()
    except Exception as exc:
        messagebox.showwarning("Atualizer", str(exc))
        dados = {}
    estilo = ttk.Style()
    estilo.theme_use("clam")
    estilo.configure("TEntry", padding=8, bordercolor="#cbd9df", fieldbackground="white")
    estilo.configure("TButton", font=("Segoe UI", 10), padding=(14, 8), background="#e2ebee",
                      foreground="#153a4a", borderwidth=0)
    estilo.configure("Salvar.TButton", foreground="white", background="#087769")
    estilo.map("Salvar.TButton", background=[("active", "#06584f")])
    topo = tk.Frame(janela, bg="#103c4b", padx=26, pady=18)
    topo.grid(row=0, column=0, sticky="ew")
    tk.Label(topo, text="ATUALIZER    /    QGIS", bg="#103c4b", fg="#9bdfcf",
             font=("Segoe UI", 10, "bold")).pack(anchor="w")
    tk.Label(topo, text="Planilhas de origem", bg="#103c4b", fg="white",
             font=("Segoe UI", 19, "bold")).pack(anchor="w")
    corpo = tk.Frame(janela, bg="#f2f6f7", padx=26, pady=18)
    corpo.grid(row=1, column=0, sticky="ew")
    corpo.columnconfigure(0, weight=1)
    campos = {}

    def procurar(tabela):
        caminho = filedialog.askopenfilename(title=ROTULOS[tabela],
                                             initialdir=str(Path(campos[tabela].get()).parent),
                                             filetypes=[("Excel", "*.xlsx *.xlsm")])
        if caminho:
            campos[tabela].set(caminho)

    for i, t in enumerate(TABELAS):
        tk.Label(corpo, text=ROTULOS[t], font=("Segoe UI", 11, "bold"), bg="#f2f6f7",
                 fg="#163f50").grid(row=2*i, column=0, sticky="w", pady=(5, 5))
        campos[t] = tk.StringVar(value=dados.get(t, ""))
        campo = ttk.Entry(corpo, textvariable=campos[t], width=65, font=("Segoe UI", 10))
        campo.grid(row=2*i+1, column=0, sticky="ew", pady=(0, 10))
        campo.xview_moveto(1)
        ttk.Button(corpo, text="Procurar…", command=lambda t=t: procurar(t)).grid(
            row=2*i+1, column=1, padx=(10, 0), pady=(0, 10))
    tk.Label(corpo, text="A aba BD de cada arquivo define a safra e as ordens de serviço.\n"
                         "O mapa é atualizado pelo botão Atualizar mapa no QGIS.",
             font=("Segoe UI", 10), justify="left", fg="#46616f", bg="#f2f6f7").grid(
                 row=4, column=0, columnspan=2, sticky="w", pady=(5, 20))

    def confirmar():
        try:
            salvar({t: campos[t].get() for t in TABELAS})
        except Exception as exc:
            messagebox.showerror("Confira as planilhas", str(exc))
            return
        messagebox.showinfo("Atualizer", "Planilhas validadas e salvas.\n"
                            "Clique em Atualizar mapa no QGIS para sincronizar.")
        janela.destroy()

    acoes = tk.Frame(corpo, bg="#f2f6f7")
    acoes.grid(row=5, column=0, columnspan=2, sticky="e")
    ttk.Button(acoes, text="Cancelar", command=janela.destroy).pack(side="left", padx=12)
    ttk.Button(acoes, text="Validar e salvar", style="Salvar.TButton", command=confirmar).pack(side="left")
    janela.bind("<Escape>", lambda event: janela.destroy())
    if "--autoteste" in sys.argv:
        janela.withdraw()
        fontes(carregar())
        janela.after(50, janela.destroy)
    janela.mainloop()


if __name__ == "__main__":
    principal()
