#!/bin/bash

# Run docker compose in detached mode with 10 clients
docker compose up --scale edge_client=10 --build -d

# CSV header
echo "timestamp,container,cpu_percent,mem_usage,mem_limit,net_in,net_out" > metrics.csv

# Collect stats every 2 seconds for 60 seconds (30 samples)
for i in {1..30}; do
    docker stats --no-stream --format \
    "{{.Name}},{{.CPUPerc}},{{.MemUsage}},{{.MemPerc}},{{.NetIO}}" | \
    while IFS= read -r line; do
        echo "$(date +%s),$line" >> metrics.csv
    done
    sleep 2
done

# Shut down containers after measurement
docker compose down

