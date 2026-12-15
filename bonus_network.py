"""Two independent bonuses: network-wide timely-service share and interactive map."""
import argparse, html, math
from collections import defaultdict
from pathlib import Path
from statistics import mean
from clean import CleanFeed
from passenger_access import read_access,event_sets
from stop_metrics import corridor_events,wait_metrics
from task4_stops import DATES,WINDOWS,verify_feed,write_csv,read_csv

def network_rows(events,stops):
    universe=sorted(set().union(*(set(e) for e in events.values())))
    if not universe: raise ValueError('Empty network')
    # fixed universe, includes absent corridors as risk=1; each corridor weighted equally
    rows=[]; summary=[]
    for day in DATES:
        for window,a,b in WINDOWS:
            block=[]
            for s,v in universe:
                es=events[day].get((s,v),[]); m=wait_metrics((t for t,r in es),a,b)
                active=any(a<=t<b for t,r in es)
                r=stops[s]; lat=float(r['stop_lat']); lon=float(r['stop_lon'])
                inside=59.6<=lat<=60.2 and 29.4<=lon<=30.8
                block.append(dict(date=day,window=window,stop_id=s,next_stop_id=v,lat=lat,lon=lon,within_team_city_bbox=inside,departures_in_window=int(sum(a<=t<b for t,r in es)),active_in_window=int(active),coverage=m.coverage,timely_share=1-m.probability_over_10))
            rows.extend(block)
            for scope,items in [('all_feed',block),('approx_city_bbox',[r for r in block if r['within_team_city_bbox']])]:
                if not items: continue
                summary.append(dict(date=day,window=window,scope=scope,corridors=len(items),platforms=len({r['stop_id'] for r in items}),active_corridors=sum(r['active_in_window'] for r in items),timely_share=mean(r['timely_share'] for r in items),mean_coverage=mean(r['coverage'] for r in items)))
    return rows,summary

def plot(summary,path):
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(9,4),layout='constrained'); x=list(range(4))
    for j,scope in enumerate(('all_feed','approx_city_bbox')):
        batch=[r for r in summary if r['scope']==scope]
        if batch: ax.bar([i+(j-.5)*.34 for i in x],[r['timely_share']*100 for r in batch],width=.33,label='Весь фид' if j==0 else 'Приближённая граница')
    ax.set_xticks(x,[f'{d[5:]}\n{w[0]}' for d in DATES for w in WINDOWS]); ax.set_ylabel('Доля ожиданий ≤ 10 мин, %'); ax.set_ylim(0,100); ax.legend(); ax.grid(axis='y',alpha=.2); fig.savefig(path,dpi=160); plt.close(fig)

def make_map(task4_rows,path):
    import folium
    from branca.element import Element, MacroElement, Template
    points=[(float(r['lat']),float(r['lon'])) for r in task4_rows]
    m=folium.Map(location=[sum(p[0] for p in points)/len(points),sum(p[1] for p in points)/len(points)],zoom_start=10,tiles=None, min_zoom=3, max_zoom=19)
    # Embedded geometry remains visible even if the online street basemap fails.
    districts=Path('data/team1_districts.geojson')
    if districts.is_file():
        folium.GeoJson(str(districts), name='Границы районов', control=False,
                       style_function=lambda feature: {'color':'#64748b','weight':1.5,'fillColor':'#cbd5e1','fillOpacity':0.08},
                       tooltip=folium.GeoJsonTooltip(fields=['name'], aliases=['Район:']),
                       interactive=False).add_to(m)
    m.get_root().header.add_child(Element('<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/maplibre-gl@4.7.1/dist/maplibre-gl.css">'))
    m.get_root().header.add_child(Element('<style>.leaflet-container{background:#e8eef2!important}.maplibre-background{position:absolute;inset:0;z-index:0;pointer-events:none}</style>'))
    for day in DATES:
        for window,_,_ in WINDOWS:
            layer=folium.FeatureGroup(name=f'{day} {window}',overlay=False,show=day==DATES[0] and window==WINDOWS[0][0])
            for r in task4_rows:
                if r['date']!=day or r['window']!=window: continue
                risk=float(r['probability_over_10']) if r['probability_over_10'] not in ('',None) else None
                color='#808080' if risk is None else '#1a9850' if risk<=.1 else '#fdae61' if risk<=.3 else '#d73027'
                e=lambda v:html.escape(str(v))
                name=e(r['stop_name']); status=('Исключена: ограничения пассажирского доступа' if r.get('access_status')=='excluded_access' else 'Нет допустимых исходящих перегонов в обе даты') if risk is None else 'Есть отправления в окне' if int(r['departures']) else 'Нет отправлений в окне'
                avg='н/д' if risk is None else '∞' if r['mean_wait_min'] in ('',None) else f"{float(r['mean_wait_min']):.2f} мин"
                risk_label='н/д' if risk is None else f'{risk:.1%}'
                popup=f"<b>{name} [{e(r['stop_id'])}]</b><br>Район: {e(r['district'])}<br>{day} {window}<br>{status}<br>Среднее ожидание: {avg}<br>Риск &gt;10 мин: {risk_label}<br>Исходящих перегонов: {e(r['corridor_count'])}<br>Маршрутов в окне: {e(r['route_count'])}<br>Отправлений: {e(r['departures'])}<br>Оценка по равновзвешенным направлениям платформы."
                folium.CircleMarker([float(r['lat']),float(r['lon'])],radius=5,color=color,fill=True,fill_opacity=.85,tooltip=folium.Tooltip(f'{name} [{e(r["stop_id"])}]: {risk_label}'),popup=folium.Popup(popup,max_width=400)).add_to(layer)
            layer.add_to(m)
    folium.LayerControl(collapsed=False).add_to(m); m.fit_bounds(points)
    m.get_root().html.add_child(Element('''<div style="position:fixed;bottom:25px;left:25px;z-index:9999;background:white;padding:10px;border:1px solid #777;color:black;font:13px Arial"><b>Риск ожидания &gt;10 мин</b><br><span style="color:#1a9850">●</span> 0–10%<br><span style="color:#fdae61">●</span> &gt;10–30%<br><span style="color:#d73027">●</span> &gt;30%<br><span style="color:#808080">●</span> н/д, нет допустимых перегонов / ограничения доступа<br>Платформа: равные веса направлений<br>Выберите один период справа вверху.<br><span id="basemap-status">Границы районов; загрузка улиц…</span></div>'''))
    # Separate non-interactive MapLibre canvas under Leaflet's overlays.
    background = MacroElement()
    background._template = Template(r"""{% macro script(this, kwargs) %}
    (function () {
        const lm = {{this._parent.get_name()}};
        const status = document.getElementById('basemap-status');
        const host = document.createElement('div');
        host.className = 'maplibre-background';
        lm.getContainer().insertBefore(host, lm.getContainer().firstChild);
        let gl = null, loaded = false, timer = null, failed = false;
        function fallback() {
            if (loaded || failed) return;
            failed = true;
            if (timer) clearTimeout(timer);
            host.style.display = 'none';
            if (status) status.textContent = 'Границы районов (уличная подложка недоступна)';
        }
        function sync() {
            if (!gl || failed) return;
            const c = lm.getCenter();
            gl.jumpTo({center:[c.lng,c.lat], zoom:lm.getZoom()-1, bearing:0, pitch:0});
        }
        function start() {
            if (failed) return;
            try {
                const c = lm.getCenter();
                gl = new maplibregl.Map({container:host, style:'https://tiles.openfreemap.org/styles/liberty',
                    center:[c.lng,c.lat], zoom:lm.getZoom()-1, interactive:false, attributionControl:false});
                gl.on('load', function() {
                    if (failed) return;
                    loaded = true;
                    clearTimeout(timer);
                    sync();
                    if (status) status.textContent = 'Уличная подложка: OpenFreeMap';
                    lm.attributionControl.addAttribution('<a href="https://openfreemap.org/">OpenFreeMap</a> © <a href="https://openmaptiles.org/">OpenMapTiles</a> · Data from <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>');
                });
                lm.on('move zoom', sync);
                lm.on('resize', function(){if(!failed){gl.resize();sync();}});
            } catch(e) {fallback();}
        }
        timer = setTimeout(fallback, 12000);
        const script = document.createElement('script');
        script.src = 'https://cdn.jsdelivr.net/npm/maplibre-gl@4.7.1/dist/maplibre-gl.js';
        script.onload = start;
        script.onerror = fallback;
        document.head.appendChild(script);
        lm.attributionControl.addAttribution('Границы районов: © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>');
    })();
    {% endmacro %}""")
    background.add_to(m)
    m.save(str(path))

def report(summary):
    lines=['# Бонусы','', '## Бонус 1. Показатель маршрутной сети города','', 'C10 = среднее по фиксированному множеству направленных перегонов долей времени, в которые можно дождаться подходящего отправления не более чем за 10 минут. Множество — объединение допустимых пассажирских перегонов активных рейсов двух дат (фильтр v3: GTFS и названия), включая неработающие в отдельном окне. Одинаковый вес каждого перегона и равномерный момент прихода. Отсутствие будущего отправления даёт 0 своевременного обслуживания. Значение выше — лучше. Это структурная доля возможностей обслуживания, не доля реальных пассажиров.', '', 'Основная область — вся маршрутная сеть петербургского фида, включая пригородные участки. Дополнительная проверка — прямоугольник из задания 1 (59,6–60,2° с.ш., 29,4–30,8° в.д.) по платформе посадки. Это не административная граница Санкт-Петербурга. Сравнение двух областей показывает чувствительность к географическому охвату.', '', '| Дата | Окно | Область | Перегоны | Платформы | C10, % |','|---|---|---|---:|---:|---:|']
    for r in summary: lines.append(f"| {r['date']} | {r['window']} | {r['scope']} | {r['corridors']} | {r['platforms']} | {100*r['timely_share']:.2f} |")
    full=[r for r in summary if r['scope']=='all_feed']; low=min(full,key=lambda r:r['timely_share']); high=max(full,key=lambda r:r['timely_share'])
    lines+=['',f"Для всей сети минимальное значение {100*low['timely_share']:.2f}% ({low['date']}, {low['window']}), максимальное {100*high['timely_share']:.2f}% ({high['date']}, {high['window']}). Размах {100*(high['timely_share']-low['timely_share']):.2f} п.п. Показатель учитывает также временно не обслуживаемые перегоны, поэтому сравнение не смещается из-за исключения отсутствующих рейсов.",'','![Сеть](../results/bonus_network.png)','','[Сводка](../results/bonus_network_summary.csv), [по перегонам](../results/bonus_network_corridors.csv).','','## Бонус 2. Интерактивная карта показателей остановок','','[Открыть HTML](../results/bonus_stops_map.html) в браузере (GitHub может показать только исходный HTML; скачайте файл). Четыре переключаемых слоя — две даты × два окна. Цвет — абсолютный риск ожидания >10 мин; всплывающая карточка — агрегированное среднее ожидание, риск, число исходящих перегонов, маршрутов и отправлений; серый цвет означает отсутствие допустимых исходящих перегонов в обе даты или исключение по доступности; причина указана в карточке. Масштабирование, перемещение и переключение слоёв. Для библиотек Leaflet и дополнительной уличной подложки OpenFreeMap нужен интернет. Если уличная подложка недоступна, остаются встроенные границы районов и маркеры. Выбор периода взаимоисключающий. Карта отображает все географически определённые stop_id трёх районов из задания 4; риск агрегирован по равновзвешенным направлениям каждой платформы. Это не все остановки города.','', 'Ограничения: плановое расписание, нет данных о фактических задержках и спросе, локальная совместимость только до следующей остановки.','']
    return '\n'.join(lines)
CARD='''# Карточка C10 — бонус 1

| Поле | Что указать |
|---|---|
| Название и вопрос | C10: какая доля сочетаний направленного перегона и момента прихода обеспечена отправлением в течение 10 минут? |
| Определение | C10 = (1/число перегонов) × сумма (1−P_stop); фиксированное объединение допустимых пассажирских перегонов за обе даты (фильтр v3). Окна 07:00–09:00, 12:00–14:00. |
| Единицы и направление | Доля или %, больше лучше. |
| Граничные случаи | Нет будущего рейса — вклад 0; совпадения не удваивают вклад; один рейс оценивается по его времени; сутки обслуживания >24:00 сохраняются; пустое множество перегонов — показатель не определён. |
| Проверка | Два перегона с P=0 и P=1 дают C10=0,5; проверка в test_bonus.py. |
| Что поощряет | Сокращение долгих ожиданий на всей сети, но возможно за счёт снятия рейсов с наиболее востребованных участков. |
| Какие ограничения | Равные веса не отражают пассажиропоток, локальная совместимость, пригородные хвосты фида; прямоугольник лишь приближение административной границы. |
'''
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('feed',nargs='?',default='data/ru-spb-feed.zip'); p.add_argument('--map-only',action='store_true',help='Regenerate map from existing task4 CSV without GTFS'); a=p.parse_args()
    if not a.map_only: verify_feed(a.feed)
    task4=read_csv('results/task4_all_platforms.csv'); assert len(task4)==4*len({r['stop_id'] for r in task4}) and len({r['stop_id'] for r in task4})>=8
    if a.map_only:
        make_map(task4,'results/bonus_stops_map.html'); print('Map regenerated from task4 CSV'); return
    f=CleanFeed(a.feed); events={}; access=read_access(f)
    for d in DATES:
        _,events[d],audit=event_sets(f,f.parse_date(d),access); del _,audit; print(d,'network corridors',len(events[d]),flush=True)
    rows,summary=network_rows(events,f.stops); assert len(summary)==8
    assert all(0<=r['timely_share']<=1 for r in rows)
    write_csv('results/bonus_network_corridors.csv',rows); write_csv('results/bonus_network_summary.csv',summary); plot(summary,'results/bonus_network.png'); make_map(task4,'results/bonus_stops_map.html')
    Path('report/bonus.md').write_text(report(summary),encoding='utf-8'); Path('report/cards/bonus_network.md').write_text(CARD,encoding='utf-8'); print('Both bonus outputs ready')
if __name__=='__main__': main()
