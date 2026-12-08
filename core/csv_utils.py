import csv

from django.http import HttpResponse


def csv_response(filename, header, rows):
    """Return an HttpResponse containing a CSV download (UTF-8 with BOM so
    Excel shows Bangla text and the taka sign correctly)."""
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        writer.writerow(row)
    return response
