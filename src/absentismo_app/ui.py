import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import ttkbootstrap as ttk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from ttkbootstrap.constants import *

from . import PACKAGE_ROOT
from .methods import (
    completar_fechas,
    extra_metrics,
    hours_theoretical,
    parse_csv,
    resumen_global,
)

# --- helper para recursos empacados con PyInstaller ---
def resource_path(rel_path: str) -> str:
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, rel_path)
    return str(PACKAGE_ROOT / rel_path)


class AbsentismoApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Absentismo Dashboard")
        self.root.geometry("1550x850")

        # Centrar la ventana
        self.center_window(1550, 850)

        # Cierre limpio
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # --- Icono de la ventana ---
        try:
            # Windows (.ico)
            self.root.iconbitmap(resource_path("assets/app.ico"))
        except Exception:
            try:
                # Linux/macOS usan PNG para iconos en tkinter
                from tkinter import PhotoImage
                self.root.iconphoto(True, PhotoImage(file=resource_path("assets/app.png")))
            except Exception:
                pass

        # Estado
        self.df = None
        self.resumen = None
        self.path_csv = None

        # Layout → Sidebar + Contenido
        self.sidebar = ttk.Frame(root, bootstyle="dark", width=200)
        self.sidebar.pack(side=LEFT, fill=Y)

        self.content = ttk.Frame(root, padding=15)
        self.content.pack(side=RIGHT, fill=BOTH, expand=YES)

        # --- Sidebar ---
        ttk.Label(self.sidebar, text="Menú", bootstyle="inverse-dark", anchor="center").pack(fill=X, pady=10)

        self.btn_cargar = ttk.Button(
            self.sidebar, text="Cargar CSV", command=self.cargar_csv, bootstyle="info"
        )
        self.btn_cargar.pack(fill=X, pady=5, padx=10)

        self.btn_exportar = ttk.Button(
            self.sidebar, text="Exportar Excel", command=self.exportar_excel, bootstyle="info-outline"
        )
        self.btn_exportar.pack(fill=X, pady=5, padx=10)

        ttk.Label(self.sidebar, text="Filtros", bootstyle="inverse-dark", anchor="center").pack(fill=X, pady=15)
        self.entry_desde = ttk.Entry(self.sidebar)
        self.entry_desde.pack(fill=X, padx=10, pady=5)
        self.entry_desde.insert(0, "YYYY-MM-DD")

        self.entry_hasta = ttk.Entry(self.sidebar)
        self.entry_hasta.pack(fill=X, padx=10, pady=5)
        self.entry_hasta.insert(0, "YYYY-MM-DD")

        # 🔘 Botón aplicar filtros
        self.btn_aplicar = ttk.Button(
            self.sidebar, text="Aplicar filtros", command=self.calcular, bootstyle="success-outline"
        )
        self.btn_aplicar.pack(fill=X, pady=15, padx=10)

        # --- Área central ---
        self.lbl_rango = ttk.Label(self.content, text="Rango: (sin datos cargados)", font=("Segoe UI", 12))
        self.lbl_rango.pack(pady=10)

        self.notebook = ttk.Notebook(self.content, bootstyle="dark")
        self.notebook.pack(fill=BOTH, expand=YES)

        # Tabs
        self.tab_global = ttk.Frame(self.notebook, padding=10)
        self.tab_diario = ttk.Frame(self.notebook, padding=10)
        self.tab_extra = ttk.Frame(self.notebook, padding=10)

        self.notebook.add(self.tab_global, text="Resumen global")
        self.notebook.add(self.tab_diario, text="Resumen diario")
        self.notebook.add(self.tab_extra, text="Métricas extra")

        # --- Global (tarjetas visuales) ---
        self.frame_global = ttk.Frame(self.tab_global)
        self.frame_global.pack(fill=BOTH, expand=YES)

        # --- Diario (tabla con scroll) ---
        cols = ("fecha", "enfermedad", "accidente", "bolsa", "permisos")
        self.tree_diario = ttk.Treeview(
            self.tab_diario, columns=cols, show="headings", height=25, bootstyle="dark"
        )
        for c in cols:
            self.tree_diario.heading(c, text=c.capitalize())
            self.tree_diario.column(c, width=120, anchor="center")
        self.tree_diario.pack(fill=BOTH, expand=YES, side=LEFT)

        scrollbar = ttk.Scrollbar(self.tab_diario, orient="vertical", command=self.tree_diario.yview)
        self.tree_diario.configure(yscroll=scrollbar.set)
        scrollbar.pack(side=RIGHT, fill=Y)

        # --- Extra (gráficos) ---
        self.frame_extra = ttk.Frame(self.tab_extra)
        self.frame_extra.pack(fill=BOTH, expand=YES)

    def center_window(self, width, height):
        """Centra la ventana en la pantalla."""
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = (screen_w // 2) - (width // 2)
        y = (screen_h // 2) - (height // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    # --- Funciones ---
    def cargar_csv(self):
        downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        path = filedialog.askopenfilename(
            filetypes=[("CSV files", "*.csv")],
            initialdir=downloads_dir
        )
        if path:
            self.path_csv = path
            df = parse_csv(path)
            df = completar_fechas(df)

            # Detectar min y max fechas
            fmin = str(df["fecha"].min())
            fmax = str(df["fecha"].max())
            self.entry_desde.delete(0, tk.END)
            self.entry_desde.insert(0, fmin)
            self.entry_hasta.delete(0, tk.END)
            self.entry_hasta.insert(0, fmax)

            messagebox.showinfo(
                "Archivo cargado",
                f"CSV cargado: {os.path.basename(path)}\nRango detectado: {fmin} → {fmax}",
            )
            self.calcular()

    def calcular(self):
        if not self.path_csv:
            return

        # Procesar
        df = parse_csv(self.path_csv)
        df = completar_fechas(df)
        df["teoricas"] = df.apply(hours_theoretical, axis=1)

        desde = self.entry_desde.get() if self.entry_desde.get() != "YYYY-MM-DD" else str(df["fecha"].min())
        hasta = self.entry_hasta.get() if self.entry_hasta.get() != "YYYY-MM-DD" else str(df["fecha"].max())

        self.resumen = resumen_global(df, (desde, hasta))
        self.df = df
        self.lbl_rango.config(text=f"Rango: {desde} a {hasta}")

        # Global → tarjetas
        self.mostrar_resumen_global()

        # Diario → tabla
        self.mostrar_resumen_diario()

        # Extra → gráficos
        self.mostrar_metricas_extra()

    def mostrar_resumen_global(self):
        for widget in self.frame_global.winfo_children():
            widget.destroy()

        if not self.resumen:
            return

        tot = self.resumen["totales"]

        def add_card(row, col, title, value, color):
            card = ttk.Frame(self.frame_global, bootstyle="secondary")
            card.grid(row=row, column=col, padx=20, pady=20, sticky="nsew")

            ttk.Label(
                card, text=title, font=("Segoe UI", 22, "bold"), anchor="center"
            ).pack(pady=(20, 25))

            ttk.Label(
                card, text=value, font=("Segoe UI", 50, "bold"), foreground=color, anchor="center"
            ).pack(pady=(0, 25))

        for r in range(2):
            self.frame_global.rowconfigure(r, weight=1)
        for c in range(3):
            self.frame_global.columnconfigure(c, weight=1)

        add_card(0, 0, "Horas teóricas", tot["horas_teoricas"], "white")
        add_card(0, 1, "Horas neto", tot["horas_neto"], "lightgreen")
        add_card(0, 2, "Bolsa", tot["bolsa"], "orange")
        add_card(1, 0, "Enfermedad", tot["enfermedad"], "red")
        add_card(1, 1, "Accidente", tot["accidente"], "yellow")
        add_card(1, 2, "Permisos", tot["permisos"], "cyan")

    def mostrar_resumen_diario(self):
        for row in self.tree_diario.get_children():
            self.tree_diario.delete(row)

        if not self.resumen:
            return

        for fecha, v in self.resumen["resumen_dias"].items():
            self.tree_diario.insert(
                "", tk.END,
                values=(fecha, v["enfermedad"], v["accidente"], v["bolsa"], v["permisos"])
            )

    def mostrar_metricas_extra(self):
        for widget in self.frame_extra.winfo_children():
            widget.destroy()

        if self.df is None or self.resumen is None:
            return

        extra = extra_metrics(self.df, self.resumen)

        ttk.Label(self.frame_extra, text=f"Tasa absentismo global: {extra['tasa_global']} %",
                  font=("Segoe UI", 12, "bold")).pack(pady=10)

        fig1, ax1 = plt.subplots(figsize=(4, 4))
        labels = list(extra["desglose"].keys())
        sizes = list(extra["desglose"].values())
        wedges, texts, autotexts = ax1.pie(
            sizes, labels=labels, autopct="%1.1f%%", startangle=90,
            colors=plt.cm.Set2.colors, wedgeprops=dict(edgecolor="black")
        )
        for t in texts: t.set(size=9, color="black")
        for at in autotexts: at.set(size=10, weight="bold", color="white")
        ax1.set_title("Desglose categorías", fontsize=12, weight="bold")
        ax1.axis("equal")
        canvas1 = FigureCanvasTkAgg(fig1, master=self.frame_extra)
        canvas1.get_tk_widget().pack(side=LEFT, fill=BOTH, expand=YES, padx=20)

        fig2, ax2 = plt.subplots(figsize=(6, 4))
        ranking = extra["ranking_trabajadores"]
        nombres = [r["nombre"] for r in ranking]
        horas = [r["faltante"] for r in ranking]
        bars = ax2.barh(nombres, horas, color=plt.cm.Blues(np.linspace(0.4, 0.9, len(nombres))))
        ax2.set_title("Top absentismo (horas)", fontsize=12, fontweight="bold")
        ax2.set_xlabel("Horas perdidas")
        ax2.invert_yaxis()
        for bar in bars:
            w = bar.get_width()
            ax2.text(w + 1, bar.get_y() + bar.get_height()/2, f"{w:.1f} h", va="center", fontsize=9)
        canvas2 = FigureCanvasTkAgg(fig2, master=self.frame_extra)
        canvas2.get_tk_widget().pack(side=RIGHT, fill=BOTH, expand=YES, padx=20)

    def exportar_excel(self):
        if self.df is None or self.resumen is None:
            messagebox.showerror("Error", "Primero carga un CSV.")
            return

        downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        save_path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")],
            initialdir=downloads_dir
        )
        if save_path:
            with pd.ExcelWriter(save_path, engine="xlsxwriter") as writer:
                pd.DataFrame([self.resumen["totales"]]).to_excel(
                    writer, sheet_name="Resumen_global", index=False
                )
                pd.DataFrame.from_dict(
                    self.resumen["resumen_dias"], orient="index"
                ).reset_index().rename(
                    columns={"index": "fecha"}
                ).to_excel(
                    writer, sheet_name="Resumen_diario", index=False
                )
                extra = extra_metrics(self.df, self.resumen)
                pd.DataFrame([extra]).to_excel(writer, sheet_name="Métricas_extra", index=False)

            messagebox.showinfo("Exportación", f"Datos exportados en: {save_path}")

    def on_close(self):
        self.root.quit()
        self.root.destroy()
        os._exit(0)


if __name__ == "__main__":
    app = ttk.Window(themename="darkly")
    AbsentismoApp(app)
    app.mainloop()
