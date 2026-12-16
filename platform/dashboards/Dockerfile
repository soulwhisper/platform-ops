FROM alpine:3.23 AS plugin
ADD --checksum=sha256:f2eb7cc22d034009448ea6a97e715391dabcbd54b146ebf110d3ba2322396bfa https://github.com/VictoriaMetrics/victorialogs-datasource/releases/download/v0.36.1/victoriametrics-logs-datasource-v0.36.1.zip /tmp/plugin.zip
RUN unzip /tmp/plugin.zip -d /plugins

FROM grafana/grafana:13.4.0
COPY --from=plugin --chown=472:0 /plugins /opt/grafana-plugins
ENV GF_PATHS_PLUGINS=/opt/grafana-plugins
