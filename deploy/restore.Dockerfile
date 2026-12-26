FROM postgres:17

COPY rds_restore.sh /rds_restore.sh
COPY pharma.sql.gz /pharma.sql.gz

USER postgres

ENTRYPOINT ["bash", "/rds_restore.sh"]
