FROM mcr.microsoft.com/azure-functions/python:4-python3.11
ENV AzureWebJobsScriptRoot=/home/site/wwwroot AzureFunctionsJobHost__Logging__Console__IsEnabled=true PYTHON_THREADPOOL_THREAD_COUNT=8
COPY requirements.txt /
RUN pip install --no-cache-dir -r /requirements.txt
COPY . /home/site/wwwroot
