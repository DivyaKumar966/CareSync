from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from core.models import PatientProfile, DoctorProfile
User=get_user_model()
class Command(BaseCommand):
    help='Create demo admin, doctor and patient accounts.'
    def handle(self,*args,**kwargs):
        admin,_=User.objects.get_or_create(username='admin',defaults={'first_name':'Hospital','last_name':'Admin','email':'admin@medicare.local','role':'admin','is_staff':True,'is_superuser':True})
        admin.role='admin'; admin.is_staff=True; admin.is_superuser=True; admin.set_password('Demo@12345'); admin.save()
        doc,_=User.objects.get_or_create(username='doctor1',defaults={'first_name':'Arun','last_name':'Kumar','email':'doctor@medicare.local','role':'doctor','phone':'9000000001'})
        doc.role='doctor'; doc.set_password('Demo@12345'); doc.save()
        DoctorProfile.objects.get_or_create(user=doc,defaults={'specialization':'General Medicine','qualification':'MBBS, MD','experience_years':8,'consultation_fee':500,'available_days':'Mon, Tue, Wed, Fri','available_time':'10:00 AM - 4:00 PM','bio':'Experienced general physician.'})
        pat,_=User.objects.get_or_create(username='patient1',defaults={'first_name':'Abinaya','last_name':'R','email':'patient@medicare.local','role':'patient','phone':'9000000002'})
        pat.role='patient'; pat.set_password('Demo@12345'); pat.save(); PatientProfile.objects.get_or_create(user=pat,defaults={'gender':'Female','blood_group':'O+'})
        self.stdout.write(self.style.SUCCESS('Demo accounts ready: admin / doctor1 / patient1 (password Demo@12345)'))
