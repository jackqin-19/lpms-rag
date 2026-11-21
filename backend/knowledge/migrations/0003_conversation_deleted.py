from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('knowledge', '0002_local_conversations')]

    operations = [
        migrations.AddField(
            model_name='conversation',
            name='deleted',
            field=models.BooleanField(default=False),
        ),
    ]
