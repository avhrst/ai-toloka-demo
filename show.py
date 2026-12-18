"""Лише форматування результатів у VS Code. Сюди не передаємо правильних відповідей."""
from html import escape
from IPython.display import HTML, display


def output(result, title="", *, accent="#1258bb"):
    status = "модель завершила відповідь" if result["finish"] == "stop" else "досягнуто ліміту"
    text = escape(result["text"]) or "<i>Модель одразу завершила генерацію.</i>"
    html = f"""<section style="margin:6px 0 16px;padding:12px 20px 14px;background:#f3f7fc;
        border-left:5px solid {accent};color:#10284b;max-width:1000px;font-family:-apple-system,Arial,sans-serif">
        <b style="color:{accent};font-size:16px">{escape(title)}</b>
        <div style="font-size:21px;line-height:1.45;margin:5px 0 9px;white-space:pre-wrap;overflow-wrap:anywhere">{text}</div>
        <span style="font-size:14px;color:#425674">Токенів {result['tokens']} · {status}</span>
        </section>"""
    display(HTML(html))


def compare(question, before, after):
    display(HTML(f'<div style="font:600 22px/1.3 -apple-system,Arial,sans-serif;margin:12px 0">{escape(question)}</div>'))
    output(before, "До навчання", accent="#495d79")
    output(after, "Після навчання", accent="#00715b")


def distribution(rows):
    items = "".join(
        f'<tr><td style="text-align:right;padding:8px 18px">{i}</td>'
        f'<td style="text-align:left;padding:8px 18px;font:18px Menlo,monospace">{escape(repr(text))}</td>'
        f'<td style="padding:8px 18px;text-align:right">{p:.2%}</td></tr>' for i, text, p in rows)
    display(HTML(f'<table style="font-size:17px;font-variant-numeric:tabular-nums"><thead><tr>'
                 f'<th>Номер</th><th>Токен</th><th>Імовірність</th></tr></thead><tbody>{items}</tbody></table>'))


def plot_loss(points):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    fig, axis = plt.subplots(figsize=(8.8, 3.25), dpi=120, facecolor="white", layout="constrained")
    x, y = zip(*points)
    navy, blue = "#152e4e", "#065dbf"
    axis.set_facecolor("white")
    axis.set_title("Помилка на тих самих чотирьох навчальних парах", loc="left",
                   fontsize=15, color=navy, pad=14, fontweight="bold")
    axis.plot(x, y, color=blue, marker="o", markersize=6, linewidth=2.5)
    axis.set_xticks(x)
    axis.set_xlabel("Кількість оновлень адаптера", fontsize=11, labelpad=9, color=navy)
    axis.set_ylabel("Середня втрата на токен", fontsize=11, labelpad=9, color=navy)
    axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}".replace(".", ",")))
    axis.set_ylim(-0.027 * max(y), max(y)*1.23)
    axis.margins(x=0.07)
    axis.grid(axis="y", color="#dbe4ef", linewidth=1)
    axis.set_axisbelow(True)
    axis.tick_params(colors=navy, length=0, pad=7, labelsize=10)
    axis.spines[:].set_visible(False)
    for i in [0,-1]:
        axis.annotate(f"{y[i]:.3g}".replace(".", ","), xy=(x[i],y[i]), xytext=(0,12),
                      textcoords="offset points", color=blue, ha="center", weight="bold", fontsize=12)
    plt.show()
    plt.close(fig)


def mask_tokens(tok, ids, mask):
    def item(i, target):
        word = "␣".join(tok.decode([i]).split(" "))
        if target:
            bg, color = "#d5f5e9", "#00543d"
        else:
            bg, color = "#eaf0f9", "#334c6e"
        return (f'<span style="display:inline-grid;text-align:center;padding:8px 11px;background:{bg};'
                f'color:{color};font:17px/1.6 Menlo,monospace">{escape(word)}<b>{target}</b></span>')
    items = "".join(item(i,m) for i,m in zip(ids,mask))
    display(HTML(f'<div style="display:flex;flex-wrap:wrap;gap:4px;margin:12px 0">{items}</div>'))


def answers(rows):
    html = []
    for q,r in rows:
        stop = "EOS" if r["finish"] == "stop" else "Ліміт"
        text = escape(r["text"]) or "<i>Порожня відповідь</i>"
        html.append(f'<tr><td style="padding:10px 12px">{escape(q)}</td>'
                    f'<td style="padding:10px 12px;font-weight:600">{text}</td>'
                    f'<td style="padding:10px 12px;font-size:15px">{stop}</td></tr>')
    display(HTML('<table style="font:18px/1.35 -apple-system,Arial,sans-serif;text-align:left">'
                 '<thead><tr><th>Запит</th><th>Відповідь</th><th>Зупинка</th></tr></thead>'
                 '<tbody>'+''.join(html)+'</tbody></table>'))


def lab_link(url):
    display(HTML(f'<a href="{escape(url)}/" style="font-size:21px;font-weight:600" target="_blank" '
                 f'rel="noopener">Відкрити лабораторію запитань на цьому Mac ↗</a>'))
