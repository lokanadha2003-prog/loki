#!/bin/bash

# Number of trials for each cipher
TRIALS=3

OUTFILE="results.csv"
SUMMARY="results_summary.csv"

# Write header if file doesn't exist
if [ ! -f "$OUTFILE" ]; then
  echo "trial,cipher,connections,total_time,conn_per_sec,bytes_per_conn,cpu_percent,mem_usage_mib,net_in_mb,net_out_mb" > "$OUTFILE"
fi

# Function to parse openssl s_time output
parse_stime_output() {
  local file=$1
  local cipher=$2
  local trial=$3

  # Example line:
  # 7300 connections in 11 real seconds, 0 bytes read per connection
  local line=$(grep "connections in" "$file" | tail -1)

  local conns=$(echo "$line" | awk '{print $1}')
  local total_time=$(echo "$line" | awk '{print $3}')
  local conn_per_sec=$(echo "$line" | awk -F';' '{print $2}' | awk '{print $1}')
  local bytes_per_conn=$(echo "$line" | awk '{print $NF}')

  # Grab server stats
  local stats=$(docker stats cloud_server --no-stream --format "{{.CPUPerc}},{{.MemUsage}},{{.NetIO}}")
  local cpu=$(echo "$stats" | cut -d',' -f1 | tr -d '%')
  local mem=$(echo "$stats" | cut -d',' -f2 | awk '{print $1}')
  local net_in=$(echo "$stats" | cut -d',' -f3 | awk '{print $1}')
  local net_out=$(echo "$stats" | cut -d',' -f3 | awk '{print $3}')

  echo "$trial,$cipher,$conns,$total_time,$conn_per_sec,$bytes_per_conn,$cpu,$mem,$net_in,$net_out" >> "$OUTFILE"
}

# Run trials for each cipher
for i in $(seq 1 $TRIALS); do
  echo "🔒 Trial $i: Strong cipher (AES256-GCM-SHA384)"
  docker compose run --rm bench_strong | tee strong_$i.log
  parse_stime_output strong_$i.log "AES256-GCM-SHA384" $i

  echo "⚡ Trial $i: Light cipher (AES128-GCM-SHA256)"
  docker compose run --rm bench_light | tee light_$i.log
  parse_stime_output light_$i.log "AES128-GCM-SHA256" $i
done

# Build summary averages
echo "cipher,avg_connections,avg_total_time,avg_conn_per_sec,avg_bytes_per_conn,avg_cpu_percent,avg_mem_usage_mib" > "$SUMMARY"

for cipher in AES256-GCM-SHA384 AES128-GCM-SHA256; do
  awk -F',' -v c="$cipher" '
    $2==c {
      conns+=$3; time+=$4; cps+=$5; bpc+=$6; cpu+=$7; mem+=$8; n++
    }
    END {
      if(n>0) printf "%s,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f\n", c, conns/n, time/n, cps/n, bpc/n, cpu/n, mem/n
    }
  ' "$OUTFILE" >> "$SUMMARY"
done

echo "All trials done. Raw results in $OUTFILE, averages in $SUMMARY"
