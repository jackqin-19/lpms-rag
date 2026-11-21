import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('knowledge', '0004_revision_processing')]
    operations = [migrations.AddField(model_name='processingtask', name='retry_of',
        field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='retries', to='knowledge.processingtask'))]
