"""Download the raw data: pixi run download."""

from sell_forecast.data import download_data

print("The SEC asks who is downloading. This is only sent to the SEC, not saved.")
name = input("Your name: ")
email = input("Your email: ")
download_data(f"{name} {email}")
