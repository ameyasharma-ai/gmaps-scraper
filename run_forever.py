import subprocess
import time
import sys
import argparse

def main():
    parser = argparse.ArgumentParser(description="24/7 Memory Safe Runner for Google Maps Scraper")
    parser.add_argument("--query", type=str, default="restaurants", help="Search query (e.g., 'restaurants')")
    parser.add_argument("--locality", type=str, default="in USA", help="Locality/Area (e.g., 'in USA')")
    parser.add_argument("--city", type=str, default="Los Angeles", help="City or specific location")
    parser.add_argument("--target", type=int, default=1500, help="Total target leads")
    parser.add_argument("--chunk_size", type=int, default=200, help="Number of leads before flushing memory")
    parser.add_argument("--end_date", type=str, default="", help="Optional end date (YYYY-MM-DD)")
    parser.add_argument("--end_time", type=str, default="", help="Optional end time (HH:MM) 24h format")
    
    args = parser.parse_args()
    
    import datetime
    deadline = None
    if args.end_date and args.end_time:
        try:
            deadline = datetime.datetime.strptime(f"{args.end_date} {args.end_time}", "%Y-%m-%d %H:%M")
        except ValueError:
            print("Invalid date/time format. Use YYYY-MM-DD and HH:MM")
    
    import os
    if os.path.exists("stop_scraper.flag"):
        os.remove("stop_scraper.flag")
        
    leads_extracted = 0
    while leads_extracted < args.target:
        import os
        if os.path.exists("stop_scraper.flag"):
            print("\n[SHUTDOWN] Stop flag detected! Terminating memory loop cleanly.")
            break
            
        if os.path.exists("target_update.txt"):
            try:
                with open("target_update.txt", "r") as f:
                    args.target = int(f.read().strip())
            except Exception:
                pass
            
        if deadline and datetime.datetime.now() > deadline:
            print(f"\n[SHUTDOWN] Deadline reached ({deadline}). Terminating memory loop cleanly.")
            # Create the stop flag so telegram bot knows it finished gracefully or just break
            break
            
        # Re-check condition if target was dynamically updated
        if leads_extracted >= args.target:
            print(f"\n[HOT SWAP] Dynamic target ({args.target}) reached! Terminating memory loop cleanly.")
            break
            
        chunk = min(args.chunk_size, args.target - leads_extracted)
        print(f"\n[MEMORY SAFE RUNNER] Launching Chromium (Targeting {chunk} new leads. Total extracted so far: {leads_extracted}/{args.target})")
        
        try:
            # We pass the chunk size to the scraper. The scraper will skip duplicates and extract exactly this many new leads.
            cmd = [
                sys.executable, "scraper.py", 
                "--query", args.query, 
                "--locality", args.locality, 
                "--city", args.city, 
                "--leads", str(chunk)
            ]
            if args.end_date:
                cmd.extend(["--end_date", args.end_date])
            if args.end_time:
                cmd.extend(["--end_time", args.end_time])
            
            result = subprocess.run(cmd, check=True)
            
            leads_extracted += chunk
            print(f"\n[MEMORY FLUSH] Successfully extracted {chunk} new leads. Flushing RAM caches and restarting browser...")
            time.sleep(3) # Give OS time to reclaim RAM
            
            
        except subprocess.CalledProcessError as e:
            print(f"\n[CRASH DETECTED] Scraper process crashed with error code {e.returncode}. Auto-restarting in 10 seconds to resume from last saved lead...")
            time.sleep(10)
            
if __name__ == "__main__":
    main()
