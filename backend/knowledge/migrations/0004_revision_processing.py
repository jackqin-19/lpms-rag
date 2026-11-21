from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('knowledge', '0003_conversation_deleted')]
    operations = [
        migrations.AddField(model_name='revision', name='original_filename', field=models.CharField(max_length=240, blank=True, default='')),
        migrations.AddField(model_name='revision', name='processing', field=models.JSONField(default=dict)),
    ]
