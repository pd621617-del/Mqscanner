import sys

with open('scan.py', 'r') as f:
    lines = f.readlines()

# 1. Add import after the last scanner import
# Find the line: "from scanners import sma50_trend as sma50_module"
for i, line in enumerate(lines):
    if line.strip() == "from scanners import sma50_trend as sma50_module":
        # Insert after this line
        lines.insert(i+1, "from scan_history import update_history, load_new_today, load_streaks, format_persistence_badge\n")
        break

# 2. Add helper function after the ScannerBucket class and before write_txt_only
# Find the ScannerBucket class end: look for the line after the class definition
# The class ends at the line before the next function or at the end of the class block.
# We'll insert after the class definition, which ends at the line with the closing of the class.
# Actually, the class is a dataclass, so it ends at the line after the last field.
# We'll find the line after the ScannerBucket class by looking for the next function or class.
# We know the next function is write_txt_only.
for i, line in enumerate(lines):
    if line.strip().startswith("def write_txt_only"):
        # Insert the helper function before this line
        helper = '''def _record_and_badge(results: list, scanner_name: str, setup: str = \"\") -> dict[str, str]:
    \"\"\"Update scan history and return {ticker: badge_string} for TXT output.\"\"\"
    tickers = [getattr(r, \"ticker\", \"\") for r in results if getattr(r, \"ticker\", \"\")]
    if not tickers:
        return {}
    try:
        update_history(scanner_name, tickers, setup=setup)
        new_today = load_new_today(scanner_name)
        streaks = load_streaks(scanner_name)
        return {
            t: format_persistence_badge(t, streaks.get(t, 1), t in new_today)
            for t in tickers
        }
    except Exception as e:
        print(f\"  [history] {scanner_name}: {e}\")
        return {}

'''
        lines.insert(i, helper)
        break

# 3. Modify each runner: add _record_and_badge call at the top of each `if results:` block
# We'll do for each runner by finding the function and then the if results: block.

# Helper to find the function and insert after the if results: line
def insert_after_if_results(lines, func_name, indent_level=4):
    # Find the function definition
    for i, line in enumerate(lines):
        if line.strip().startswith(f"def {func_name}"):
            # Now find the if results: block within this function
            # We'll look for the line that starts with "if results:" (with possible indentation)
            j = i
            while j < len(lines):
                if lines[j].strip().startswith("if results:"):
                    # Insert after this line, with the same indentation
                    indent = len(lines[j]) - len(lines[j].lstrip())
                    lines.insert(j+1, " " * indent + "_record_and_badge(results, \"" + func_name.capitalize() + "\", \"\" + (\"_\" if func_name == \"run_pullback\" else \"\") + \"\\n\")\n")
                    # Actually, we need to use the exact setup string as per the update.
                    # But we don't have the setup string from the update? We'll use a placeholder.
                    # The update says:
                    #   In run_surf(): _record_and_badge(surf_results, \"SurfEMA921\", \"surf_pass\")
                    #   In run_pullback(): _record_and_badge(results, \"Pullback\", \"tight_risk\")
                    #   In run_minervini(): _record_and_badge(results, \"Minervini\", \"sepa_or_technical_watch\")
                    #   In run_qull(): for each sub-scanner, different setup.
                    # We'll handle each function separately.
                    break
                j += 1
            break

# Since we need to handle each function differently, we'll do it manually.

# Instead, let's do a more direct approach: we know the functions and we can replace the if results: block.

# We'll do each function one by one.

# First, let's find the run_surf function and replace its if results: block.
for i, line in enumerate(lines):
    if line.strip().startswith("def run_surf"):
        # Find the if results: block inside this function
        j = i
        while j < len(lines):
            if lines[j].strip().startswith("if results:"):
                # We'll replace the line after the if results: line with our call, but we want to insert at the top.
                # Actually, we want to insert at the top of the if block, so after the if results: line and before the next line.
                indent = len(lines[j]) - len(lines[j].lstrip())
                # Insert the call line
                lines.insert(j+1, " " * indent + "    _record_and_badge(surf_results, \"SurfEMA921\", \"surf_pass\")\n")
                break
            j += 1
        break

# Similarly for run_pullback
for i, line in enumerate(lines):
    if line.strip().startswith("def run_pullback"):
        j = i
        while j < len(lines):
            if lines[j].strip().startswith("if results:"):
                indent = len(lines[j]) - len(lines[j].lstrip())
                lines.insert(j+1, " " * indent + "    _record_and_badge(results, \"Pullback\", \"tight_risk\")\n")
                break
            j += 1
        break

# run_minervini
for i, line in enumerate(lines):
    if line.strip().startswith("def run_minervini"):
        j = i
        while j < len(lines):
            if lines[j].strip().startswith("if results:"):
                indent = len(lines[j]) - len(lines[j].lstrip())
                lines.insert(j+1, " " * indent + "    _record_and_badge(results, \"Minervini\", \"sepa_or_technical_watch\")\n")
                break
            j += 1
        break

# run_qull: note that run_qull has three if blocks for each sub-scanner.
# We'll need to insert in each of them.
# Let's find the run_qull function and then look for the three if blocks.
for i, line in enumerate(lines):
    if line.strip().startswith("def run_qull"):
        j = i
        while j < len(lines):
            # We'll look for the three if blocks: one for ep_results, one for para_results, one for breakout_results
            if lines[j].strip().startswith("if ep_results or para_results or breakout_results:"):
                # This is the outer if, we need to look inside for the three separate ifs? Actually, the update says:
                #   if ep_results or para_results or breakout_results:
                #       _record_and_badge(ep_results,       \"QullEP\",        \"episodic_pivot\")
                #       _record_and_badge(para_results,     \"QullParabolic\", \"parabolic_long\")
                #       _record_and_badge(breakout_results, \"QullBreakout\",  \"breakout_flag\")
                # So we need to insert after this if line, but before the first _record_and_badge? Actually, we want to insert at the top of the if block.
                # We'll insert after this line.
                indent = len(lines[j]) - len(lines[j].lstrip())
                lines.insert(j+1, " " * indent + "    _record_and_badge(ep_results,       \"QullEP\",        \"episodic_pivot\")\n")
                lines.insert(j+2, " " * indent + "    _record_and_badge(para_results,     \"QullParabolic\", \"parabolic_long\")\n")
                lines.insert(j+3, " " * indent + "    _record_and_badge(breakout_results, \"QullBreakout\",  \"breakout_flag\")\n")
                # We inserted three lines, so we need to adjust j? We'll break and then continue.
                break
            j += 1
        break

# Write back
with open('scan.py', 'w') as f:
    f.writelines(lines)
