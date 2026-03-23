from django.db.models.signals import pre_save
from django.dispatch import receiver
from django.core.mail import send_mail
from django.conf import settings


@receiver(pre_save, sender='tracker.DefectReport')
def notify_tester_on_status_change(sender, instance, **kwargs):
    """
    当缺陷状态发生变更时，向提供了邮箱的测试者发送通知邮件。
    若缺陷被标记为 Resolved，同时通知所有依赖此缺陷的重复报告的测试者。
    """
    # 新创建的记录（尚无 pk）不触发通知
    if not instance.pk:
        return

    try:
        old = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        return

    if old.status == instance.status:
        return  # 状态未变，不发送

    _send_notification(instance, old.status, instance.status)

    # 当父级缺陷状态变更时，递归通知所有重复报告的测试者
    if instance.status != old.status:
        _notify_duplicate_testers(instance, instance.status)


def _send_notification(defect, old_status, new_status):
    """向测试者发送状态变更通知"""
    if not defect.tester_email:
        return

    subject = f"[BetaTrax] Defect #{defect.pk} Status Update: {new_status}"
    body = (
        f"Dear Tester {defect.tester_id},\n\n"
        f"The status of your defect report has been updated.\n\n"
        f"  Report  : #{defect.pk} – {defect.title}\n"
        f"  Product : {defect.product.name}\n"
        f"  Version : {defect.beta_version.version_number}\n"
        f"  Old Status: {old_status}\n"
        f"  New Status: {new_status}\n\n"
        f"Thank you for participating in our beta testing programme.\n\n"
        f"BetaTrax System\n"
    )
    send_mail(
        subject,
        body,
        settings.DEFAULT_FROM_EMAIL,
        [defect.tester_email],
        fail_silently=True,
    )


def _notify_duplicate_testers(parent_defect, new_status):
    """递归通知所有将被此缺陷修复覆盖的重复报告测试者"""
    for dup in parent_defect.duplicates.all():
        if dup.tester_email:
            subject = f"[BetaTrax] Defect #{dup.pk} Update (via related Defect #{parent_defect.pk})"
            body = (
                f"Dear Tester {dup.tester_id},\n\n"
                f"A defect related to your report (#{dup.pk} – {dup.title}) "
                f"has been updated.\n\n"
                f"  Related Report: #{parent_defect.pk} – {parent_defect.title}\n"
                f"  New Status    : {new_status}\n\n"
                f"Your reported defect will be resolved as a consequence of "
                f"fixing the related defect.\n\n"
                f"BetaTrax System\n"
            )
            send_mail(
                subject,
                body,
                settings.DEFAULT_FROM_EMAIL,
                [dup.tester_email],
                fail_silently=True,
            )
        # 递归处理更深层的重复链
        _notify_duplicate_testers(dup, new_status)