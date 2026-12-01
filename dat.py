import kagglehub

# Download latest version
path = kagglehub.dataset_download("yapwh1208/supermarket-sales-data")

print("Path to dataset files:", path)