from django.contrib import admin
from django.urls import include, path

admin.site.site_header = 'Invoice Manager Administration'
admin.site.site_title = 'Invoice Manager Admin'
admin.site.index_title = 'Manage customers and invoices'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('', include('billing.urls')),
]
