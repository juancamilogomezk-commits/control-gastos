"""Control de gastos e ingresos - Streamlit + Google Sheets.
Ejecutar en tu PC:  streamlit run app.py
"""
import hmac

import altair as alt
import pandas as pd
import streamlit as st

from almacen import FUENTES_INICIALES, ahora, conectar

st.set_page_config(page_title="Control de gastos", page_icon="💰", layout="centered")

PERSONAS = ["Camilo", "Laura"]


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
    return a.listar_gastos(), a.listar_dependencias(), a.listar_ingresos()


def a_df(filas, columnas):
    df = pd.DataFrame(filas, columns=columnas)
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    df["mes"] = df["fecha"].dt.strftime("%Y-%m")
    return df


pedir_clave()
st.title("💰 Control de gastos e ingresos")

if "aviso" in st.session_state:
    st.success(st.session_state.pop("aviso"))

gastos, dependencias, ingresos = cargar()
COL_G = ["id", "fecha", "dependencia", "valor", "descripcion", "registrado_por"]
COL_I = ["id", "fecha", "fuente", "valor", "descripcion", "registrado_por"]
df_g = a_df(gastos, COL_G)
df_i = a_df(ingresos, COL_I)

# ---------- Registro ----------
quien = st.radio("¿Quién registra?", PERSONAS, horizontal=True)

tab_g, tab_i = st.tabs(["➖ Nuevo gasto", "➕ Nuevo ingreso"])

with tab_g:
    with st.form("nuevo_gasto", clear_on_submit=True):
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

with tab_i:
    fuentes = sorted(set(FUENTES_INICIALES) | set(df_i["fuente"].dropna().astype(str)) - {""})
    with st.form("nuevo_ingreso", clear_on_submit=True):
        valor_i = st.number_input("Valor", min_value=0.0, value=0.0, step=1000.0,
                                  format="%.2f", key="valor_i")
        fecha_i = st.date_input("Fecha", value=ahora().date(), key="fecha_i")
        elegida_i = st.selectbox("Fuente del ingreso", [""] + fuentes)
        nueva_i = st.text_input("…o escribe una fuente nueva")
        desc_i = st.text_input("Descripción (opcional)", key="desc_i")
        enviar_i = st.form_submit_button("Guardar ingreso", use_container_width=True)
    if enviar_i:
        fuente = nueva_i.strip() or elegida_i
        if valor_i <= 0:
            st.error("Ingresa un valor mayor que 0.")
        elif not fuente:
            st.error("Elige o escribe una fuente.")
        else:
            almacen().guardar_ingreso(valor_i, fecha_i, fuente, desc_i.strip(), quien)
            cargar.clear()
            st.session_state["aviso"] = "Ingreso guardado ✔"
            st.rerun()

# ---------- Filtros ----------
st.divider()
st.subheader("📊 Ver")
if st.button("🔄 Actualizar"):
    cargar.clear()
    st.rerun()

persona = st.radio("Mostrar de", ["Todos", *PERSONAS], horizontal=True)
meses = sorted(set(df_g["mes"].dropna()) | set(df_i["mes"].dropna()), reverse=True)
mes = st.selectbox("Mes", ["Todos los meses", *meses])


def filtrar(df):
    if persona != "Todos":
        df = df[df["registrado_por"] == persona]
    if mes != "Todos los meses":
        df = df[df["mes"] == mes]
    return df


fg, fi = filtrar(df_g), filtrar(df_i)
tot_g, tot_i = fg["valor"].sum(), fi["valor"].sum()

c1, c2, c3 = st.columns(3)
c1.metric("Ingresos", dinero(tot_i))
c2.metric("Gastos", dinero(tot_g))
c3.metric("Saldo", dinero(tot_i - tot_g))

# ---------- Comparación ingresos vs gastos ----------
st.subheader("Ingresos vs gastos")
if fg.empty and fi.empty:
    st.info("No hay movimientos con este filtro.")
else:
    por_mes = pd.concat([
        fi.groupby("mes")["valor"].sum().rename("Ingresos"),
        fg.groupby("mes")["valor"].sum().rename("Gastos"),
    ], axis=1).fillna(0).reset_index().rename(columns={"index": "mes"})
    largo = por_mes.melt("mes", var_name="Tipo", value_name="Valor")
    grafica = alt.Chart(largo).mark_bar().encode(
        x=alt.X("mes:N", title="Mes"),
        xOffset="Tipo:N",
        y=alt.Y("Valor:Q", title="Valor"),
        color=alt.Color("Tipo:N", scale=alt.Scale(domain=["Ingresos", "Gastos"],
                                                  range=["#2e9e5b", "#d9534f"])),
        tooltip=["mes", "Tipo", alt.Tooltip("Valor:Q", format=",.0f")],
    )
    st.altair_chart(grafica, use_container_width=True)
    resumen_mes = por_mes.assign(Saldo=por_mes["Ingresos"] - por_mes["Gastos"]).sort_values("mes", ascending=False)
    for c in ["Ingresos", "Gastos", "Saldo"]:
        resumen_mes[c] = resumen_mes[c].map(dinero)
    st.dataframe(resumen_mes.rename(columns={"mes": "Mes"}), hide_index=True)

# ---------- Detalle de gastos ----------
st.subheader("Gasto por dependencia")
if not fg.empty:
    def detalle(g):
        mayor = g.loc[g["valor"].idxmax()]
        ultimo = g.loc[g["fecha"].idxmax()]
        por_p = g.groupby("registrado_por")["valor"].sum()
        return pd.Series({
            "Total": g["valor"].sum(),
            "Gastos": len(g),
            "Promedio": g["valor"].mean(),
            "Camilo": por_p.get("Camilo", 0.0),
            "Laura": por_p.get("Laura", 0.0),
            "Mayor gasto": f'{dinero(mayor["valor"])} · {mayor["descripcion"] or "sin descripción"}',
            "Último gasto": f'{ultimo["fecha"]:%Y-%m-%d} · {dinero(ultimo["valor"])} · {ultimo["descripcion"] or "sin descripción"}',
        })

    resumen = (fg.groupby("dependencia")[fg.columns.tolist()].apply(detalle)
                 .sort_values("Total", ascending=False).reset_index())
    # Al pasar el cursor (o tocar) una barra aparece el detalle de esa dependencia
    barras = alt.Chart(resumen).mark_bar().encode(
        x=alt.X("dependencia:N", sort=None, title="Dependencia", axis=alt.Axis(labelAngle=-40)),
        y=alt.Y("Total:Q", title="Total gastado"),
        tooltip=[
            alt.Tooltip("dependencia:N", title="Dependencia"),
            alt.Tooltip("Total:Q", format=",.0f"),
            alt.Tooltip("Gastos:Q", title="N.º de gastos"),
            alt.Tooltip("Promedio:Q", format=",.0f"),
            alt.Tooltip("Camilo:Q", title="Camilo", format=",.0f"),
            alt.Tooltip("Laura:Q", title="Laura", format=",.0f"),
            alt.Tooltip("Mayor gasto:N"),
            alt.Tooltip("Último gasto:N"),
        ],
    )
    st.altair_chart(barras, use_container_width=True)
    t = resumen[["dependencia", "Total", "Gastos"]].copy()
    t["Total"] = t["Total"].map(dinero)
    st.dataframe(t.rename(columns={"dependencia": "Dependencia"}), hide_index=True)
else:
    st.info("No hay gastos con este filtro.")

tab_lg, tab_li = st.tabs(["Gastos registrados", "Ingresos registrados"])
with tab_lg:
    if not fg.empty:
        t = fg[["fecha", "dependencia", "valor", "descripcion", "registrado_por"]].copy()
        t["fecha"] = t["fecha"].dt.strftime("%Y-%m-%d")
        t["valor"] = t["valor"].map(dinero)
        t.columns = ["Fecha", "Dependencia", "Valor", "Descripción", "Registró"]
        st.dataframe(t, hide_index=True)
with tab_li:
    if not fi.empty:
        t = fi[["fecha", "fuente", "valor", "descripcion", "registrado_por"]].copy()
        t["fecha"] = t["fecha"].dt.strftime("%Y-%m-%d")
        t["valor"] = t["valor"].map(dinero)
        t.columns = ["Fecha", "Fuente", "Valor", "Descripción", "Registró"]
        st.dataframe(t, hide_index=True)
    else:
        st.info("No hay ingresos con este filtro.")

# ---------- Eliminar ----------
with st.expander("🗑 Eliminar un registro"):
    tipo = st.radio("Tipo", ["Gasto", "Ingreso"], horizontal=True)
    filas = gastos if tipo == "Gasto" else ingresos
    if filas:
        por_id = {g["id"]: g for g in filas}
        etiqueta = "dependencia" if tipo == "Gasto" else "fuente"
        sel = st.selectbox(
            f"{tipo} a eliminar", list(por_id),
            format_func=lambda i: f'{por_id[i]["fecha"]} · {por_id[i][etiqueta]} · '
                                  f'{dinero(por_id[i]["valor"])} · {por_id[i]["descripcion"]}')
        if st.button(f"Eliminar {tipo.lower()} seleccionado"):
            if tipo == "Gasto":
                almacen().eliminar_gasto(sel)
            else:
                almacen().eliminar_ingreso(sel)
            cargar.clear()
            st.session_state["aviso"] = f"{tipo} eliminado."
            st.rerun()
    else:
        st.info("No hay registros.")
