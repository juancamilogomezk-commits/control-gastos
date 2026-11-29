"""Control de gastos - Streamlit + Google Sheets.
Ejecutar en tu PC:  streamlit run app.py
"""
import hmac

import pandas as pd
import streamlit as st

from almacen import ahora, conectar

st.set_page_config(page_title="Control de gastos", page_icon="💰", layout="centered")


def dinero(v):
    return f"${v:,.2f}"


# ---------- Acceso con clave ----------
def pedir_clave():
    if st.session_state.get("ok"):
        return
    st.title("💰 Control de gastos")
    clave = st.text_input("Clave de acceso", type="password")
    if st.button("Entrar"):
        if hmac.compare_digest(clave, st.secrets["clave_acceso"]):
            st.session_state["ok"] = True
            st.rerun()
        else:
            st.error("Clave incorrecta.")
    st.stop()


# ---------- Datos ----------
@st.cache_resource
def almacen():
    return conectar(st.secrets)


@st.cache_data(ttl=20)
def cargar():
    a = almacen()
    return a.listar_gastos(), a.listar_dependencias()


pedir_clave()
st.title("💰 Control de gastos")

if "aviso" in st.session_state:
    st.success(st.session_state.pop("aviso"))

gastos, dependencias = cargar()

# ---------- Formulario ----------
quien = st.radio("¿Quién registra?", ["Camilo", "Laura"], horizontal=True)

with st.form("nuevo_gasto", clear_on_submit=True):
    st.subheader("Nuevo gasto")
    valor = st.number_input("Valor", min_value=0.0, value=0.0, step=1000.0, format="%.2f")
    fecha = st.date_input("Fecha", value=ahora().date())
    elegida = st.selectbox("Dependencia", [""] + dependencias)
    nueva = st.text_input("…o escribe una dependencia nueva")
    descripcion = st.text_input("Descripción (opcional)")
    enviar = st.form_submit_button("Guardar gasto", use_container_width=True)

if enviar:
    dependencia = nueva.strip() or elegida
    if valor <= 0:
        st.error("Ingresa un valor mayor que 0.")
    elif not dependencia:
        st.error("Elige o escribe una dependencia.")
    else:
        almacen().guardar_gasto(valor, fecha, dependencia, descripcion.strip(), quien)
        cargar.clear()
        st.session_state["aviso"] = "Gasto guardado ✔"
        st.rerun()

# ---------- Resumen ----------
if st.button("🔄 Actualizar"):
    cargar.clear()
    st.rerun()

df = pd.DataFrame(gastos)
total = df["valor"].sum() if not df.empty else 0.0
st.metric("Total gastado", dinero(total))

if not df.empty:
    st.subheader("Gasto por dependencia")
    resumen = (df.groupby("dependencia")["valor"].sum()
                 .sort_values(ascending=False).reset_index())
    # Gráfico de barras: una barra por dependencia
    st.bar_chart(resumen.set_index("dependencia")["valor"])
    # Tabla con los mismos totales
    tabla_res = resumen.copy()
    tabla_res["valor"] = tabla_res["valor"].map(dinero)
    st.dataframe(tabla_res.rename(columns={"dependencia": "Dependencia", "valor": "Total"}),
                 hide_index=True)

    st.subheader("Gastos registrados")
    tabla = df[["fecha", "dependencia", "valor", "descripcion", "registrado_por"]].copy()
    tabla["valor"] = tabla["valor"].map(dinero)
    tabla.columns = ["Fecha", "Dependencia", "Valor", "Descripción", "Registró"]
    st.dataframe(tabla, hide_index=True)

    with st.expander("🗑 Eliminar un gasto"):
        por_id = {g["id"]: g for g in gastos}
        sel = st.selectbox(
            "Gasto a eliminar", list(por_id),
            format_func=lambda i: f'{por_id[i]["fecha"]} · {por_id[i]["dependencia"]} · '
                                  f'{dinero(por_id[i]["valor"])} · {por_id[i]["descripcion"]}')
        if st.button("Eliminar gasto seleccionado"):
            almacen().eliminar_gasto(sel)
            cargar.clear()
            st.session_state["aviso"] = "Gasto eliminado."
            st.rerun()
else:
    st.info("Aún no hay gastos registrados.")
