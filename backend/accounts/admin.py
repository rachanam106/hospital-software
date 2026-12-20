from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Branch, Clinic, Membership, User

admin.site.register(User, UserAdmin)
admin.site.register(Clinic)
admin.site.register(Branch)
admin.site.register(Membership)
