FROM easorar-odoo-base:19.0

USER root

COPY docker/odoo.conf /etc/odoo/odoo.conf
RUN chown odoo:odoo /etc/odoo/odoo.conf && chmod 644 /etc/odoo/odoo.conf

RUN mkdir -p /opt/odoo/addons/shared /opt/odoo/addons/third_party /opt/odoo/addons/customers \
    && chown -R odoo:odoo /opt/odoo/addons

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

USER odoo
WORKDIR /opt/odoo
