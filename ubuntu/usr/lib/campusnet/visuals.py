"""Original, resolution-independent Qt icon artwork and UI palette."""
from PyQt5.QtCore import Qt, QPointF, QRectF, QSize
from PyQt5.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QTextCharFormat, QSyntaxHighlighter

INK = '#173b38'
GREEN = '#187c68'
MUTED = '#64827c'

def _line(p, *points):
    path=QPainterPath(QPointF(*points[0]))
    for xy in points[1:]: path.lineTo(QPointF(*xy))
    p.drawPath(path)

def draw_symbol(p, name, color):
    p.setPen(QPen(QColor(color), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    if name=='wifi':
        for x,y,w,h in ((2.3,4.7,19.4,19.4),(5.7,8.1,12.6,12.6),(9.1,11.5,5.8,5.8)):
            p.drawArc(QRectF(x,y,w,h),45*16,90*16)
        p.setPen(Qt.NoPen); p.setBrush(QColor(color)); p.drawEllipse(QPointF(12,17.5),1.25,1.25)
    elif name=='dashboard':
        for x,y in ((3,3),(13,3),(3,13),(13,13)):
            p.drawRoundedRect(QRectF(x,y,8,8),2,2)
    elif name=='settings':
        p.drawEllipse(QPointF(12,12),3.1,3.1)
        p.drawEllipse(QPointF(12,12),7.2,7.2)
        for a,b in (((12,1.5),(12,4)),((12,20),(12,22.5)),((1.5,12),(4,12)),((20,12),(22.5,12)),((4.6,4.6),(6.4,6.4)),((17.6,17.6),(19.4,19.4)),((19.4,4.6),(17.6,6.4)),((6.4,17.6),(4.6,19.4))): _line(p,a,b)
    elif name=='play':
        _line(p,(8,4),(20,12),(8,20),(8,4))
    elif name=='stop':
        p.drawRoundedRect(QRectF(5,5,14,14),2,2)
    elif name=='refresh':
        p.drawArc(QRectF(4,4,16,16),35*16,285*16); _line(p,(20,3),(20,9),(14,9))
    elif name=='search':
        p.drawEllipse(QPointF(10,10),6.5,6.5); _line(p,(15,15),(21,21))
    elif name=='copy':
        p.drawRoundedRect(QRectF(8,8,12,13),2,2)
        _line(p,(15,4),(5,4),(4,5),(4,16))
    elif name=='save':
        p.drawRoundedRect(QRectF(3,3,18,18),2,2)
        _line(p,(7,3),(7,9),(17,9),(17,3)); p.drawRoundedRect(QRectF(7,13,10,8),1,1)
    elif name=='lock':
        p.drawRoundedRect(QRectF(5,10,14,11),2,2); p.drawArc(QRectF(8,3,8,12),0,180*16); _line(p,(12,14),(12,17))
    elif name=='power':
        p.drawArc(QRectF(4,4,16,17),117*16,306*16); _line(p,(12,2),(12,10))
    elif name=='log':
        p.drawRoundedRect(QRectF(4,3,16,18),2,2)
        for y,n in ((8,16),(12,16),(16,13)): _line(p,(8,y),(n,y))
    elif name=='check':
        _line(p,(5,12),(10,17),(20,7))
    elif name=='network':
        p.drawRoundedRect(QRectF(3,5,18,11),2,2); _line(p,(12,16),(12,20)); _line(p,(7,20),(17,20))
    elif name=='warning':
        _line(p,(12,3),(22,20),(2,20),(12,3)); _line(p,(12,9),(12,13))
        p.drawPoint(QPointF(12,16.5))
    elif name=='exit':
        _line(p,(12,4),(4,4),(4,20),(12,20))
        _line(p,(10,12),(21,12)); _line(p,(17,8),(21,12),(17,16))
    elif name=='eye':
        path=QPainterPath(QPointF(2,12)); path.cubicTo(7,4,17,4,22,12); path.cubicTo(17,20,7,20,2,12); p.drawPath(path); p.drawEllipse(QPointF(12,12),2.6,2.6)
    elif name=='eye-off':
        path=QPainterPath(QPointF(2,12)); path.cubicTo(7,4,17,4,22,12); path.cubicTo(17,20,7,20,2,12); p.drawPath(path); _line(p,(4,3),(21,21))
    else:
        p.drawEllipse(QRectF(4,4,16,16))

def symbol(name, color=INK, size=24):
    pm=QPixmap(size,size); pm.fill(Qt.transparent)
    p=QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.scale(size/24,size/24)
    draw_symbol(p,name,color); p.end(); return pm

def icon(name, color=INK):
    result=QIcon()
    for size in (16,24,32,48):
        result.addPixmap(symbol(name,color,size))
        result.addPixmap(symbol(name,'#9cafaa',size),QIcon.Disabled)
    return result

def brand_pixmap(size, state=None):
    pm=QPixmap(size,size); pm.fill(Qt.transparent)
    p=QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.scale(size/64,size/64)
    p.setPen(Qt.NoPen); p.setBrush(QColor('#126454')); p.drawRoundedRect(QRectF(2,2,60,60),15,15)
    p.setBrush(QColor('#188471')); p.drawRoundedRect(QRectF(8,8,48,48),12,12)
    p.save(); p.translate(9,6); p.scale(1.95,1.95); draw_symbol(p,'wifi','#ffffff'); p.restore()
    if state:
        dot={'online':'#34d399','offline':'#fbbf24','paused':'#f87171','working':'#60a5fa','inactive':'#a4b7b5'}.get(state,'#a4b7b5')
        p.setPen(QPen(QColor('#ffffff'),2.6)); p.setBrush(QColor(dot)); p.drawEllipse(QPointF(50,50),10,10)
    p.end(); return pm

def brand_icon(state=None):
    out=QIcon()
    for size in (16,24,32,48,64,128,256): out.addPixmap(brand_pixmap(size,state))
    return out

class LogHighlight(QSyntaxHighlighter):
    def highlightBlock(self, text):
        for key,color in (('WARNING','#a55b0a'),('ERROR','#b83c3c'),('INFO','#197462')):
            pos=text.find(key)
            if pos>=0:
                fmt=QTextCharFormat(); fmt.setForeground(QColor(color)); fmt.setFontWeight(75)
                self.setFormat(pos,len(key),fmt)
