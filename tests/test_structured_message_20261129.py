import os
import pytest
from message_dialog_contract import validate_sections

SECTIONS = [dict(type='field',caption='リポジトリ',value='FRB Launch',emphasis=True),
            dict(type='field',caption='コミットメッセージ',value='日本語'),
            dict(type='list',caption='変更対象',items=[f' M src/{i}.py' for i in range(53)]),
            dict(type='details',caption='詳細情報',value='C:/long/path.py'),
            dict(type='warning',value='未追跡ファイルも対象です。')]

def test_contract():
    assert validate_sections(SECTIONS)==SECTIONS
    warning_list = dict(type="list", caption="警告", items=["注意"], tone="warning")
    assert validate_sections([warning_list]) == [warning_list]
    with pytest.raises(ValueError): validate_sections([{**warning_list, "tone": "unknown"}])
    for invalid in [None, {}, [{'type':'unknown'}], [{'type':'list','caption':'x','items':[1]}], [{'type':'field','caption':'x','value':'x','emphasis':'true'}], [{'type':'details','value':'x'}]]:
        with pytest.raises(ValueError): validate_sections(invalid)

def test_render_independent_scroll_and_safe_default():
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    pytest.importorskip('PySide6')
    from PySide6.QtWidgets import QApplication,QWidget,QMessageBox,QTextEdit,QLabel,QToolButton
    from message_dialog import build_message_dialog
    app=QApplication.instance() or QApplication([])
    owner=QWidget(); owner.show()
    buttons=QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No
    dialog=build_message_dialog(owner,QMessageBox.Icon.Warning,'Git Commit — 実行確認','実行しますか？',buttons=buttons,sections=SECTIONS)
    dialog.show(); app.processEvents()
    view=dialog.findChild(QTextEdit,'structuredMessageList')
    assert view.toPlainText().splitlines()==SECTIONS[2]['items']
    assert view.verticalScrollBar().maximum()>0
    labels={label.text():label for label in dialog.findChildren(QLabel)}
    assert labels['FRB Launch'].isVisible() and labels['変更対象：53件'].isVisible()
    assert not labels['C:/long/path.py'].isVisible()
    dialog.findChild(QToolButton).click();app.processEvents()
    assert labels['C:/long/path.py'].isVisible()
    assert dialog.button(QMessageBox.StandardButton.No).isDefault()
    dialog.reject(); assert dialog.result()==QMessageBox.StandardButton.No.value
    owner.close()


def test_structured_light_and_dark_visual_roles():
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    pytest.importorskip('PySide6')
    from PySide6.QtWidgets import QApplication,QWidget,QMessageBox,QTextEdit,QFrame,QLabel
    from message_dialog import build_message_dialog
    app=QApplication.instance() or QApplication([])
    owner=QWidget();owner.show()
    sections=SECTIONS+[dict(type='list',caption='警告一覧',items=['注意'],tone='warning')]
    for theme in ('light','dark'):
        owner.color_theme=theme
        # Broad host rule is the regression: child surface must override it.
        owner.setStyleSheet('QWidget { background:#edf5f0; color:#607a6d; } QLabel { font-size:11px; }')
        dialog=build_message_dialog(owner,QMessageBox.Icon.Information,'状態','',sections=sections)
        dialog.show();app.processEvents()
        cards=dialog.findChildren(QFrame,'structuredMessageCard')
        assert cards and cards[0].isVisible()
        views=dialog.findChildren(QTextEdit,'structuredMessageList')
        assert len(views)==2 and views[1].property('warning') is True
        # Read actual painted pixels on the normal list and warning list.
        expected='#ffffff' if theme=='light' else '#222e2c'
        assert views[0].viewport().grab().toImage().pixelColor(1,1).name()==expected
        assert views[1].viewport().grab().toImage().pixelColor(1,1).name()==('#fff8e8' if theme=='light' else '#42382b')
        labels={x.text():x for x in dialog.findChildren(QLabel)}
        assert labels['FRB Launch'].property('structuredDialogRole')=='emphasis'
        assert labels['リポジトリ'].property('structuredDialogRole')=='caption'
        dialog.close()
    owner.close()
