#!/usr/bin/env python3
"""Генерирует дашборд Grafana для Лабы 8: статус и шарды, JVM heap и GC, диск и watermark."""
import json
import sys

DS = {"type": "prometheus", "uid": "prometheus"}
panels = []
pid = 0
y = 0


def nid():
    global pid
    pid += 1
    return pid


def row(title):
    global y
    panels.append({"type": "row", "title": title, "id": nid(), "collapsed": False,
                   "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "panels": []})
    y += 1


def target(expr, legend="", ref="A", instant=False):
    t = {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": ref}
    if instant:
        t["instant"] = True
        t["range"] = False
    return t


def stat(title, exprs, x, w, h=5, unit="none", mappings=None, thresholds=None, desc="", decimals=None, color_mode="background"):
    fc = {"defaults": {"unit": unit, "mappings": mappings or [],
                       "thresholds": thresholds or {"mode": "absolute", "steps": [{"color": "green", "value": None}]},
                       "color": {"mode": "thresholds"}}, "overrides": []}
    if decimals is not None:
        fc["defaults"]["decimals"] = decimals
    panels.append({"type": "stat", "title": title, "id": nid(), "datasource": DS, "description": desc,
                   "gridPos": {"h": h, "w": w, "x": x, "y": y},
                   "targets": [target(e, l, chr(65 + i)) for i, (e, l) in enumerate(exprs)],
                   "fieldConfig": fc,
                   "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                               "colorMode": color_mode, "graphMode": "none", "textMode": "auto",
                               "justifyMode": "center", "orientation": "auto"}})


def ts(title, exprs, x, w, h=8, unit="none", desc="", thresholds=None, min_=None, max_=None, threshold_style="off", overrides=None):
    d = {"unit": unit, "custom": {"lineWidth": 2, "fillOpacity": 10, "showPoints": "never",
                                  "thresholdsStyle": {"mode": threshold_style}},
         "color": {"mode": "palette-classic"}}
    if thresholds:
        d["thresholds"] = thresholds
    if min_ is not None:
        d["min"] = min_
    if max_ is not None:
        d["max"] = max_
    panels.append({"type": "timeseries", "title": title, "id": nid(), "datasource": DS, "description": desc,
                   "gridPos": {"h": h, "w": w, "x": x, "y": y},
                   "targets": [target(e, l, chr(65 + i)) for i, (e, l) in enumerate(exprs)],
                   "fieldConfig": {"defaults": d, "overrides": overrides or []},
                   "options": {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
                               "tooltip": {"mode": "multi", "sort": "none"}}})


# Сумма с весами: green=0, yellow=1, red=2 (у активного цвета значение 1, у остальных 0).
STATUS = ('sum(elasticsearch_cluster_health_status{color="yellow"}) '
          '+ 2 * sum(elasticsearch_cluster_health_status{color="red"})')
STATUS_MAP = [{"type": "value", "options": {
    "0": {"text": "GREEN", "color": "green", "index": 0},
    "1": {"text": "YELLOW", "color": "yellow", "index": 1},
    "2": {"text": "RED", "color": "red", "index": 2}}}]
DOWN_MAP = [{"type": "special", "options": {"match": "null", "result": {"text": "нет данных", "color": "red"}}}]

HEAP_PCT = ('100 * sum by (name) (elasticsearch_jvm_memory_used_bytes{area="heap"}) '
            '/ sum by (name) (elasticsearch_jvm_memory_max_bytes{area="heap"})')
DISK_PCT = ('100 * (1 - sum by (name) (elasticsearch_filesystem_data_available_bytes) '
            '/ sum by (name) (elasticsearch_filesystem_data_size_bytes))')

# --- Статус и шарды ---
row("Статус кластера и шарды")
stat("Статус кластера", [(STATUS, "")], 0, 5, mappings=STATUS_MAP + DOWN_MAP,
     thresholds={"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "yellow", "value": 1}, {"color": "red", "value": 2}]},
     desc="green — все шарды размещены; yellow — primary на месте, часть реплик нет; red — часть primary не размещена, данные этих шардов недоступны.")
stat("Узлов в кластере", [("max(elasticsearch_cluster_health_number_of_nodes)", "")], 5, 4,
     desc="Сколько узлов видит кластер. Падение числа — первый признак потери узла.", color_mode="value")
stat("Unassigned shards", [("max(elasticsearch_cluster_health_unassigned_shards)", "")], 9, 5,
     thresholds={"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "yellow", "value": 1}]},
     desc="Шарды, которые кластер не смог разместить: реплика без второго узла, нехватка диска, ограничения размещения.")
stat("Активные шарды: primary / всего", [("max(elasticsearch_cluster_health_active_primary_shards)", "primary"),
                                          ("max(elasticsearch_cluster_health_active_shards)", "всего")], 14, 6, color_mode="value",
     desc="Сколько шардов работает. Если всего = primary, ни у одного индекса нет живой реплики.")
stat("Initializing / relocating", [("max(elasticsearch_cluster_health_initializing_shards)", "init"),
                                    ("max(elasticsearch_cluster_health_relocating_shards)", "reloc")], 20, 4, color_mode="value",
     desc="Шарды в движении: восстановление после рестарта или перенос между узлами.")
y += 5
ts("Шарды по состоянию", [("max(elasticsearch_cluster_health_active_primary_shards)", "active primary"),
                           ("max(elasticsearch_cluster_health_active_shards)", "active всего"),
                           ("max(elasticsearch_cluster_health_unassigned_shards)", "unassigned"),
                           ("max(elasticsearch_cluster_health_initializing_shards)", "initializing"),
                           ("max(elasticsearch_cluster_health_relocating_shards)", "relocating")], 0, 12,
   desc="История размещения шардов: видно, когда появились неразмещённые реплики и когда rollover добавил индекс.", min_=0)
ts("Статус кластера во времени", [(STATUS, "0 green · 1 yellow · 2 red")], 12, 12, min_=0, max_=2,
   thresholds={"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "yellow", "value": 1}, {"color": "red", "value": 2}]},
   threshold_style="area", desc="0 — green, 1 — yellow, 2 — red.")
y += 8

# --- JVM ---
row("JVM heap и сборка мусора")
ts("Heap used, % от max", [(HEAP_PCT, "{{name}}")], 0, 12, unit="percent", min_=0, max_=100,
   thresholds={"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "orange", "value": 75}, {"color": "red", "value": 85}]},
   threshold_style="line",
   desc="Пила — норма: heap наполняется и очищается сборщиком. Опасно, когда нижние точки пилы ползут вверх и держатся выше 75–85%: впереди долгие паузы GC и OutOfMemory.")
ts("Heap: used / committed / max", [('sum by (name) (elasticsearch_jvm_memory_used_bytes{area="heap"})', "used {{name}}"),
                                     ('sum by (name) (elasticsearch_jvm_memory_committed_bytes{area="heap"})', "committed {{name}}"),
                                     ('sum by (name) (elasticsearch_jvm_memory_max_bytes{area="heap"})', "max {{name}}")], 12, 12, unit="bytes", min_=0,
   desc="Абсолютные значения heap. max задан в ES_JAVA_OPTS (-Xmx1g).")
y += 8
ts("GC: сборок в секунду", [("sum by (gc) (rate(elasticsearch_jvm_gc_collection_seconds_count[1m]))", "{{gc}}")], 0, 12, unit="ops", min_=0,
   desc="young — частые и короткие, норма. Рост old-сборок означает, что heap не справляется.")
ts("GC: доля времени в паузах", [("sum by (gc) (rate(elasticsearch_jvm_gc_collection_seconds_sum[1m]))", "{{gc}}")], 12, 12, unit="percentunit", min_=0,
   desc="Какую долю секунды JVM провела в сборке мусора. Узел, который всё время собирает мусор, не отвечает на запросы.")
y += 8

# --- Диск ---
row("Диск и watermark")
ts("Заполнение диска с данными и пороги watermark", [
    (DISK_PCT, "занято {{name}}"),
    ("100 * max(elasticsearch_clustersettings_allocation_watermark_low_ratio)", "low watermark"),
    ("100 * max(elasticsearch_clustersettings_allocation_watermark_high_ratio)", "high watermark"),
    ("100 * max(elasticsearch_clustersettings_allocation_watermark_flood_stage_ratio)", "flood-stage")], 0, 16, unit="percent", min_=0, max_=100,
   desc="low — на узел перестают размещать новые шарды; high — шарды начинают уводить с узла; flood-stage — индексы на узле становятся read-only, запись логов встаёт.",
   overrides=[{"matcher": {"id": "byRegexp", "options": ".*watermark|flood-stage"},
               "properties": [{"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 10]}},
                              {"id": "custom.fillOpacity", "value": 0}]}])
stat("Свободно на диске", [("min(elasticsearch_filesystem_data_available_bytes)", "")], 16, 4, h=4, unit="bytes", color_mode="value",
     desc="Сколько осталось под данные на узле.")
stat("Занято, %", [(f"max({DISK_PCT})", "")], 20, 4, h=4, unit="percent", decimals=1,
     thresholds={"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "yellow", "value": 85}, {"color": "orange", "value": 90}, {"color": "red", "value": 95}]},
     desc="Цвета по умолчательным порогам: 85 / 90 / 95%.")
stat("Размер индексов логов", [('sum(elasticsearch_indices_store_size_bytes_primary{index=~"neoshop.*"})', "")], 16, 8, h=4, unit="bytes", color_mode="value",
     desc="Сколько занимают индексы NeoShop (только primary). Растёт с логами, падает, когда ILM удаляет старые индексы.")
y += 8

dash = {"title": "NeoShop — Elasticsearch", "uid": "neoshop-elasticsearch", "tags": ["neoshop", "elasticsearch", "lab-8"],
        "timezone": "browser", "schemaVersion": 41, "version": 1, "refresh": "15s",
        "time": {"from": "now-1h", "to": "now"}, "panels": panels, "editable": True, "graphTooltip": 1}
json.dump(dash, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(len(panels), "panels")
