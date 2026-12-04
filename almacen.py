"""Guarda y lee los gastos en una hoja de Google Sheets."""
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import gspread
from google.oauth2.service_account import Credentials

ZONA = ZoneInfo("America/Bogota")
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
ENCABEZADOS = ["id", "fecha", "dependencia", "valor", "descripcion", "registrado_por", "creado_en"]
ENCABEZADOS_ING = ["id", "fecha", "fuente", "valor", "descripcion", "registrado_por", "creado_en"]
FUENTES_INICIALES = ["Salario", "Honorarios", "Ventas", "Arriendos", "Otros"]
DEPENDENCIAS_INICIALES = ["Alimentación", "Transporte", "Vivienda", "Servicios",
                          "Salud", "Educación", "Entretenimiento", "Otros"]


def ahora():
    return datetime.now(ZONA)


class Almacen:
    def __init__(self, libro):
        self.gastos = self._hoja(libro, "gastos", ENCABEZADOS)
        self.deps = self._hoja(libro, "dependencias", ["nombre"],
                               [[d] for d in DEPENDENCIAS_INICIALES])
        self.ingresos = self._hoja(libro, "ingresos", ENCABEZADOS_ING)

    @staticmethod
    def _hoja(libro, nombre, encabezados, filas=None):
        """Devuelve la pestaña; si no existe, la crea con sus encabezados."""
        try:
            return libro.worksheet(nombre)
        except gspread.WorksheetNotFound:
            hoja = libro.add_worksheet(title=nombre, rows=1000, cols=len(encabezados))
            hoja.append_row(encabezados)
            for fila in filas or []:
                hoja.append_row(fila)
            return hoja

    # --- dependencias ---
    def listar_dependencias(self):
        return sorted(v for v in self.deps.col_values(1)[1:] if v)

    def agregar_dependencia(self, nombre):
        if nombre not in self.listar_dependencias():
            self.deps.append_row([nombre])

    # --- gastos ---
    def guardar_gasto(self, valor, fecha, dependencia, descripcion="", registrado_por=""):
        self.agregar_dependencia(dependencia)
        self.gastos.append_row(
            ["g" + uuid.uuid4().hex[:10], str(fecha), dependencia, float(valor),
             descripcion, registrado_por, ahora().isoformat(timespec="seconds")],
            value_input_option="RAW",
        )

    def listar_gastos(self):
        filas = self.gastos.get_all_records()
        for f in filas:
            f["id"] = str(f["id"])
            f["valor"] = float(f["valor"])
        return sorted(filas, key=lambda f: (str(f["fecha"]), str(f["creado_en"])), reverse=True)

    def eliminar_gasto(self, gasto_id):
        celda = self.gastos.find(gasto_id, in_column=1)
        if celda:
            self.gastos.delete_rows(celda.row)

    # --- ingresos ---
    def guardar_ingreso(self, valor, fecha, fuente, descripcion="", registrado_por=""):
        self.ingresos.append_row(
            ["i" + uuid.uuid4().hex[:10], str(fecha), fuente, float(valor),
             descripcion, registrado_por, ahora().isoformat(timespec="seconds")],
            value_input_option="RAW",
        )

    def listar_ingresos(self):
        filas = self.ingresos.get_all_records()
        for f in filas:
            f["id"] = str(f["id"])
            f["valor"] = float(f["valor"])
        return sorted(filas, key=lambda f: (str(f["fecha"]), str(f["creado_en"])), reverse=True)

    def eliminar_ingreso(self, ingreso_id):
        celda = self.ingresos.find(ingreso_id, in_column=1)
        if celda:
            self.ingresos.delete_rows(celda.row)


def conectar(secretos):
    """Crea el Almacen a partir de los secretos de Streamlit."""
    credenciales = Credentials.from_service_account_info(
        dict(secretos["gcp_service_account"]), scopes=SCOPES)
    libro = gspread.authorize(credenciales).open_by_key(secretos["sheet_id"])
    return Almacen(libro)
