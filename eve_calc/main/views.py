from django.shortcuts import redirect
from django.views import View


class MainView(View):

    def get(self, request):
        return redirect('calculate')
