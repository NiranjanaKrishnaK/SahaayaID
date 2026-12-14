"""Accessible single-window desktop workflows."""
import cv2
import numpy as np
import time
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QImage, QPixmap, QColor
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QLabel, QPushButton, QLineEdit,
    QTextEdit, QVBoxLayout, QHBoxLayout, QFormLayout, QListWidget, QMessageBox, QInputDialog, QFrame,
    QProgressBar, QScrollArea, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)
from .. import security
from ..admin import AdminAuth
from ..banking import Banking
from ..camera_worker import CameraWorker
from ..enrollment import save_enrollment
from ..liveness import LivenessChallenge, FaceMeshTracker
from ..recognition import load_gallery
from config import SAMPLE_COUNT


def format_inr(paise, decimals=True):
    negative=paise<0; rupees,subunit=divmod(abs(int(paise)),100)
    digits=str(rupees)
    if len(digits)>3:
        tail=digits[-3:]; leading=digits[:-3]; groups=[]
        while leading:
            groups.insert(0,leading[-2:]); leading=leading[:-2]
        digits=",".join(groups+[tail])
    sign="-" if negative else ""
    return f"{sign}\u20b9{digits}.{subunit:02d}" if decimals else f"{sign}\u20b9{digits}"


def money(paise): return format_inr(paise)

SCANNER_STAGES=("CAMERA INITIALIZATION","MTCNN FACE DETECTION & ALIGNMENT","MEDIAPIPE FACIAL MESH",
                "FACENET 512-D EMBEDDING","COSINE SIMILARITY MATCHING","LIVENESS VERIFICATION","ACCESS DECISION")
CUSTOMER_STEPS=("Position your face","Verifying your identity","Checking physical presence","Access decision")
ENROLL_SAMPLE_TARGET=22


class Window(QMainWindow):
    def __init__(self, db, key, engine, threshold, camera_index):
        super().__init__(); self.db,self.key,self.engine,self.threshold,self.camera_index=db,key,engine,threshold,camera_index
        self.auth=AdminAuth(db); self.banking=Banking(db); self.admin=False; self.customer_id=None
        self.worker=None; self.latest_frame=None; self.samples=[]; self.gallery=None; self.match_id=None; self.challenge=None; self.challenge_complete=False
        self.mesh_tracker=None; self.access_authorized=False; self._stage_cache={}
        self.candidate_id=None; self.candidate_box=None; self.candidate_streak=0
        self.selected_id=None; self.selected_box=None; self.selected_lost_since=None
        self.unknown_box=None; self.unknown_streak=0; self.result_active=False; self.result_deadline=None
        self.enroll_box=None; self.enroll_stable=0; self.enroll_last_sample=0.0
        self.setWindowTitle("SAHAAYA ID | Assisted Banking Kiosk"); self.resize(1280,850)
        self.show_auth()

    def page(self, title, status="SYSTEM ONLINE", scroll=None):
        if scroll is None: scroll=title!="IDENTITY CHECK"
        self.stop_camera()
        w=QWidget(); outer=QVBoxLayout(w); outer.setContentsMargins(26,18,26,18); outer.setSpacing(8)
        h=QLabel(title); h.setObjectName("title"); outer.addWidget(h)
        s=QLabel(status); s.setObjectName("status"); outer.addWidget(s)
        body=QWidget(); content=QVBoxLayout(body); content.setContentsMargins(0,4,0,0); content.setSpacing(10)
        if scroll:
            area=QScrollArea(); area.setObjectName("pageScrollArea"); area.setWidgetResizable(True)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            area.setWidget(body); outer.addWidget(area,1)
        else:
            outer.addWidget(body,1)
        self.setCentralWidget(w); return content, s

    def message(self, title, body): QMessageBox.information(self,title,body)
    def error(self, body): QMessageBox.warning(self,"SAHAAYA ID",body)
    def button(self, label, fn):
        b=QPushButton(label); b.setMinimumHeight(44)
        if label.lower().startswith("delete"):
            b.setObjectName("dangerAction")
        elif label.lower().startswith(("admin access","logout","cancel","back","restart camera","pause camera","resume camera","stop camera","retake samples")):
            b.setObjectName("secondaryAction")
        b.clicked.connect(fn); return b

    def show_auth(self):
        self.stop_camera()
        self.show_kiosk()

    def show_admin_access(self):
        if self.db.has_admin(): self.show_login()
        else: self.show_setup()

    def show_setup(self):
        l,_=self.page("SAHAAYA ID  /  ADMIN SETUP","FIRST LAUNCH · CREATE ADMINISTRATOR ACCOUNT")
        form=QFormLayout(); form.setHorizontalSpacing(16); form.setVerticalSpacing(12)
        self.user=QLineEdit(); self.pw=QLineEdit(); self.pw.setEchoMode(QLineEdit.Password)
        self.pw2=QLineEdit(); self.pw2.setEchoMode(QLineEdit.Password)
        form.addRow("Administrator username",self.user); form.addRow("Password (10+ characters)",self.pw); form.addRow("Confirm password",self.pw2); l.addLayout(form)
        l.addWidget(self.button("Create administrator account",self.setup_admin))
        l.addWidget(self.button("Back to customer kiosk",self.show_kiosk))

    def setup_admin(self):
        if self.pw.text()!=self.pw2.text(): return self.error("Passwords do not match.")
        try: self.auth.setup(self.user.text(),self.pw.text())
        except Exception as e: return self.error(str(e))
        self.admin=True; self.show_admin()

    def show_login(self):
        l,_=self.page("SAHAAYA ID  /  ADMIN LOGIN","SECURE ADMINISTRATOR ACCESS")
        form=QFormLayout(); form.setHorizontalSpacing(16); form.setVerticalSpacing(12)
        self.user=QLineEdit(); self.pw=QLineEdit(); self.pw.setEchoMode(QLineEdit.Password)
        form.addRow("Username",self.user); form.addRow("Password",self.pw); l.addLayout(form)
        l.addWidget(self.button("Unlock administrator dashboard",self.login_admin))
        l.addStretch(1); l.addWidget(QLabel("Administrator access is required for customer enrollment and records."))
        l.addWidget(self.button("Back to customer kiosk",self.show_kiosk))

    def login_admin(self):
        try: ok=self.auth.login(self.user.text(),self.pw.text())
        except Exception as e: return self.error(str(e))
        if ok: self.admin=True; self.show_admin()
        else: self.error("Login failed. Five failed attempts trigger a 60-second lockout.")

    def show_admin(self):
        if not self.admin: return self.show_login()
        customers=self.db.customers(); l,_=self.page("ADMIN CONTROL CENTER",f"SYSTEM ONLINE  ·  {len(customers)} REGISTERED CUSTOMERS")
        row=QHBoxLayout(); row.addWidget(self.button("New enrollment",self.show_enroll)); row.addWidget(self.button("Scanner diagnostics",self.show_diagnostics)); row.addWidget(self.button("Delete selected",self.delete_customer)); row.addWidget(self.button("Logout",self.logout)); l.addLayout(row)
        self.customer_search=QLineEdit(); self.customer_search.setPlaceholderText("Search by customer ID or name"); l.addWidget(self.customer_search)
        self.customer_list=QListWidget()
        for c in customers: self.customer_list.addItem(f"{c['customer_id']}  ·  {c['full_name']}  ·  enrolled {c['created_at'][:10]}")
        self.customer_list.itemDoubleClicked.connect(self.view_customer)
        self.customer_search.textChanged.connect(self.filter_customers)
        l.addWidget(QLabel("CUSTOMER RECORDS")); l.addWidget(self.customer_list,2)
        l.addWidget(QLabel("RECENT ENROLLMENT ACTIVITY"))
        recent=QListWidget()
        for a in self.db.recent_activity(): recent.addItem(f"{a['created_at'][:16]}  ·  {a['event']}  ·  {a['customer_id'] or ''}")
        l.addWidget(recent,1)

    def filter_customers(self,text):
        query=text.casefold().strip()
        for index in range(self.customer_list.count()):
            item=self.customer_list.item(index)
            item.setHidden(query not in item.text().casefold())

    def show_diagnostics(self):
        if not self.admin: return self.show_login()
        l,_=self.page("SCANNER DIAGNOSTICS","ADMINISTRATOR ONLY · LIVE TECHNICAL STATUS")
        for index,title in enumerate(SCANNER_STAGES,1):
            state,detail=self._stage_cache.get(index,("pending","Not yet run"))
            label=QLabel(f"{index:02d}  {title}\n{state.upper()} · {detail}"); label.setWordWrap(True); l.addWidget(label)
        l.addStretch(1); l.addWidget(self.button("Back to admin dashboard",self.show_admin))

    def view_customer(self, item):
        cid=item.text().split("  ·  ")[0]
        c=self.db.customer(cid)
        if c:
            self.message("Customer record",f"Customer ID: {c['customer_id']}\nName: {c['full_name']}\nAssistance notes: {c['notes'] or 'None'}\nEnrolled: {c['created_at']}\nDemo balance: {money(c['balance_cents'])}")

    def delete_customer(self):
        item=self.customer_list.currentItem()
        if not item: return self.error("Select a customer first.")
        cid=item.text().split("  ·  ")[0]
        if QMessageBox.question(self,"Confirm deletion",f"Permanently delete {cid} and its encrypted biometrics?") == QMessageBox.Yes:
            self.db.delete_customer(cid); self.show_admin()

    def show_enroll(self):
        if not self.admin: return self.show_login()
        l,self.status=self.page("CUSTOMER ENROLLMENT","ADMINISTRATOR AUTHENTICATED · CAPTURE 4 FACE SAMPLES")
        self.status.setText(f"ADMINISTRATOR AUTHENTICATED · AUTOMATIC CAPTURE · {ENROLL_SAMPLE_TARGET} DISTINCT SAMPLES")
        form=QFormLayout(); form.setHorizontalSpacing(16); form.setVerticalSpacing(12)
        self.cid=QLineEdit(); self.name=QLineEdit(); self.notes=QTextEdit(); self.notes.setMaximumHeight(65)
        form.addRow("Unique customer ID",self.cid); form.addRow("Full name",self.name); form.addRow("Assistance notes (optional)",self.notes); l.addLayout(form)
        self.preview_kind="enroll"
        self.preview=QLabel("Starting webcam automatically…"); self.preview.setAlignment(Qt.AlignCenter); self.preview.setMinimumSize(760,360); self.preview.setStyleSheet("background:#080b0a;border:1px solid #35dca2")
        self.preview.setMinimumSize(420,220)
        l.addWidget(self.preview,1)
        self.progress=QLabel(f"AUTOMATIC SAMPLES · 0/{SAMPLE_COUNT} · Keep one face centered and move your head slightly when prompted.")
        l.addWidget(self.progress)
        self.sample_bar=QProgressBar(); self.sample_bar.setRange(0,ENROLL_SAMPLE_TARGET); self.sample_bar.setValue(0); self.sample_bar.setFormat("%v / %m valid samples"); l.addWidget(self.sample_bar)
        controls=QHBoxLayout(); controls.addWidget(self.button("Pause camera",self.pause_enroll_camera)); controls.addWidget(self.button("Resume camera",self.resume_enroll_camera))
        controls.addWidget(self.button("Stop camera",self.stop_enroll_camera)); controls.addWidget(self.button("Restart camera",self.restart_enroll_camera)); controls.addWidget(self.button("Retake samples",self.retake_samples)); l.addLayout(controls)
        row=QHBoxLayout(); self.save_button=self.button("Save enrollment",self.finish_enroll); self.save_button.setEnabled(False)
        row.addWidget(self.save_button); row.addWidget(self.button("Cancel",self.stop_and_admin)); l.addLayout(row)
        self.samples=[]; self.enroll_box=None; self.enroll_stable=0; self.enroll_last_sample=0.0
        page_widget=self.centralWidget()
        QTimer.singleShot(0,lambda: self.start_camera("enroll") if self.centralWidget() is page_widget else None)

    def finish_enroll(self):
        if not self.admin: return self.show_login()
        if len(self.samples)<ENROLL_SAMPLE_TARGET: return self.error(f"Capture {ENROLL_SAMPLE_TARGET} distinct, valid samples before saving.")
        try: save_enrollment(self.db,self.key,self.cid.text(),self.name.text(),self.notes.toPlainText(),self.samples)
        except Exception as e: return self.error(str(e))
        self.message("Enrollment complete","Customer profile and encrypted face samples saved locally."); self.stop_and_admin()

    def pause_enroll_camera(self):
        if self.worker and self.worker.isRunning(): self.worker.pause(); self.status.setText("CAMERA PAUSED · PRESS RESUME WHEN READY")

    def resume_enroll_camera(self):
        if not self.worker or not self.worker.isRunning(): self.start_camera("enroll")
        else: self.worker.resume(); self.status.setText("CAMERA RESUMED · LOOK AT THE CAMERA")

    def stop_enroll_camera(self):
        self.stop_camera(); self.status.setText("CAMERA STOPPED · RESUME OR RESTART TO CONTINUE")

    def restart_enroll_camera(self):
        self.stop_camera(); self.start_camera("enroll")

    def retake_samples(self):
        self.stop_camera()
        self.samples.clear(); self.enroll_box=None; self.enroll_stable=0; self.enroll_last_sample=0.0
        self.sample_bar.setValue(0); self.save_button.setEnabled(False)
        self.progress.setText(f"AUTOMATIC SAMPLES · 0/{ENROLL_SAMPLE_TARGET} · Retake started; follow head-position prompts.")
        self.start_camera("enroll")

    def show_kiosk(self):
        self.stop_camera(); self.match_id=None; self.challenge=None; self.challenge_complete=False; self.access_authorized=False
        self.candidate_id=None; self.candidate_box=None; self.candidate_streak=0; self.selected_id=None; self.selected_box=None
        self.selected_lost_since=None; self.unknown_box=None; self.unknown_streak=0; self.result_active=False; self.result_deadline=None
        self._stage_cache={}
        l,self.status=self.page("IDENTITY CHECK","WAITING FOR CUSTOMER · STARTING WEBCAM")
        self.preview_kind="recognize"
        self.preview=QLabel("Starting webcam automatically…"); self.preview.setAlignment(Qt.AlignCenter); self.preview.setMinimumSize(800,450); self.preview.setStyleSheet("background:#080b0a;border:2px solid #35dca2")
        self.preview.setMinimumSize(420,280)
        brand=QLabel("SAHAAYA ID · IDENTITY-LEVEL ASSISTED BANKING"); brand.setStyleSheet("color:#55ffc0;font-size:18px;font-weight:700")
        l.addWidget(brand)
        l.addWidget(QLabel("SECURE, LOCAL IDENTITY VERIFICATION"))
        instruction=QLabel("Look at the camera and remain alone in the frame."); instruction.setWordWrap(True); instruction.setStyleSheet("color:#55ffc0;font-size:21px;font-weight:700;padding:4px")
        self.customer_instruction=instruction
        l.addWidget(instruction)
        content=QHBoxLayout(); content.setSpacing(18); content.addWidget(self.preview,3)
        panel=QFrame(); panel.setObjectName("scannerPanel"); panel.setMinimumWidth(300); panel.setMaximumWidth(340)
        panel_layout=QVBoxLayout(panel); panel_layout.setContentsMargins(14,16,14,16); panel_layout.setSpacing(8)
        panel_layout.addWidget(QLabel("YOUR VERIFICATION"))
        self.stage_rows=[]
        for index,title in enumerate(CUSTOMER_STEPS,1):
            row_widget=QWidget(); row=QHBoxLayout(row_widget); row.setContentsMargins(0,4,0,4); row.setSpacing(8)
            number=QLabel(f"{index:02d}"); number.setObjectName("stageNumber"); number.setFixedWidth(30)
            text=QVBoxLayout(); heading=QLabel(title); heading.setWordWrap(True); heading.setObjectName("stageTitle")
            detail=QLabel("Waiting"); detail.setWordWrap(True); detail.setObjectName("stagePending")
            text.addWidget(heading); text.addWidget(detail); row.addWidget(number); row.addLayout(text,1); panel_layout.addWidget(row_widget)
            self.stage_rows.append((detail,heading,number))
        self.customer_progress=QProgressBar(); self.customer_progress.setRange(0,4); self.customer_progress.setValue(0); self.customer_progress.setFormat("%v of 4 steps complete")
        panel_layout.addWidget(self.customer_progress)
        panel_layout.addStretch(1)
        content.addWidget(panel,1); l.addLayout(content,1)
        row=QHBoxLayout(); row.addWidget(self.button("Restart camera",lambda:self.start_camera("recognize"))); row.addStretch(1)
        admin_button=self.button("ADMIN ACCESS",self.show_admin_access); admin_button.setObjectName("adminAccess"); row.addWidget(admin_button); l.addLayout(row)
        for i in range(1,8): self.set_stage(i,"pending","Waiting")
        self.set_stage(1,"processing","Opening camera")
        page_widget=self.centralWidget()
        QTimer.singleShot(0,lambda: self.start_camera("recognize") if self.centralWidget() is page_widget else None)

    def start_camera(self, mode):
        if self.worker and self.worker.isRunning(): return
        self.mode=mode
        if mode=="recognize":
            try: self.gallery=load_gallery(self.db,self.key)
            except Exception as e: return self.error(f"Biometric storage could not be read: {e}")
            self.status.setText("NO CUSTOMERS ENROLLED · ACCESS WILL BE DENIED" if not self.gallery else "WAITING FOR CUSTOMER")
        self.worker=CameraWorker(self.camera_index,self.process_frame,self); self.worker.frame_ready.connect(self.show_frame); self.worker.error.connect(self.camera_error)
        self.worker.camera_ready.connect(lambda: self.set_stage(1,"success","Camera stream ready") if mode=="recognize" else None)
        self.worker.processing_error.connect(self.scanner_processing_error if mode=="recognize" else self.camera_error)
        self.worker.start()

    def process_frame(self, frame):
        self.latest_frame=frame.copy()
        if self.mode=="enroll": return self.process_enrollment_frame(frame)
        return self.process_scanner_frame(frame)

    def process_scanner_frame(self, frame):
        if self.result_active: return frame
        if self.mesh_tracker is None: self.mesh_tracker=FaceMeshTracker()
        crops,boxes,probabilities=self.engine.detect_and_align(frame)
        if self.challenge:
            face_event=self._selected_face_event(len(boxes),None,self.selected_id)
            if len(boxes)!=1:
                self.selected_lost_since=self.selected_lost_since or time.monotonic()
                self.set_stage(6,"processing","Return to the camera; verification paused")
                self.instruction_text.emit("Please remain alone in the scanning area." if face_event=="multiple" else "Please return to the camera and remain alone in the frame.")
                if time.monotonic()-self.selected_lost_since>3.5: self.finish_access(False,"We could not keep track of your face. Please try again or ask bank staff for help.")
                return frame
            box=tuple(map(int,boxes[0]))
            self.set_stage(2,"success","Face remains in view")
            self.draw_tracking_box(frame,box)
            embeddings=self.engine.embed_aligned([crops[0]])
            cid=None
            if embeddings and embeddings[0].shape==(512,) and np.isfinite(embeddings[0]).all(): cid,_=self.engine.identify(embeddings[0],self.gallery,self.threshold)
            face_event=self._selected_face_event(1,cid,self.selected_id)
            if face_event!="same-person":
                if face_event=="different-person": self.finish_access(False,"A different person entered the scan. Please try again or ask bank staff for help.")
                else:
                    self.selected_lost_since=self.selected_lost_since or time.monotonic()
                    self.instruction_text.emit("Please look at the camera again. Verification is paused.")
                    if time.monotonic()-self.selected_lost_since>3.5: self.finish_access(False,"Your identity could not be confirmed continuously. Please try again or ask bank staff for help.")
                return frame
            if not self._boxes_contiguous(self.selected_box,box):
                self.selected_lost_since=self.selected_lost_since or time.monotonic()
                self.instruction_text.emit("Please return to your previous position and keep your face centered.")
                self.set_stage(6,"processing","Face position changed; presence check paused")
                if time.monotonic()-self.selected_lost_since>3.5: self.finish_access(False,"We lost track of your position. Please try again or ask bank staff for help.")
                return frame
            self.selected_lost_since=None; self.selected_box=box
            landmarks=self.mesh_tracker.process(frame); FaceMeshTracker.draw(frame,landmarks)
            if landmarks is None:
                self.set_stage(3,"processing","Keep your face centered")
                self.instruction_text.emit("Keep your face centered and clearly visible.")
                return frame
            self.set_stage(3,"success","Face landmarks remain visible")
            if self.challenge_complete: return frame
            passed,text=self.challenge.process_landmarks(landmarks)
            if text=="CHALLENGE TIMED OUT": self.finish_access(False,"The presence check timed out. Please try again or ask bank staff for help."); return frame
            if passed:
                self.challenge_complete=True; self.access_authorized=True
                self.set_stage(6,"success","Presence check passed"); self.set_stage(7,"success","Access granted")
                self.identity_passed.emit(self.match_id)
            else:
                remaining=max(0,int(self.challenge.timeout-(time.monotonic()-self.challenge.started)))
                phrase={"BLINK BOTH EYES":"Please blink both eyes naturally, then open them.","TURN HEAD LEFT":"Please gently turn your head to your left.","TURN HEAD RIGHT":"Please gently turn your head to your right."}.get(text,"Keep your face centered and follow the instruction.")
                self.instruction_text.emit(phrase)
                self.set_stage(6,"processing",f"Follow the instruction · {remaining} seconds")
                self.set_stage(7,"processing","Waiting for the presence check")
            return frame
        self.set_stage(2,"processing","Detecting and aligning face")
        if not boxes:
            self.set_stage(2,"processing","Searching for a face")
            for i in range(3,8): self.set_stage(i,"pending","Waiting")
            self.candidate_id=None; self.candidate_box=None; self.candidate_streak=0; self.unknown_box=None; self.unknown_streak=0
            self.instruction_text.emit("Look at the camera and remain alone in the frame.")
            self.state_text.emit("WAITING FOR CUSTOMER"); return frame
        if len(boxes)>1:
            self.candidate_id=None; self.candidate_box=None; self.candidate_streak=0
            self.set_stage(2,"failure","Multiple faces detected")
            self.instruction_text.emit("Please remain alone in the scanning area.")
            self.state_text.emit("PLEASE REMAIN ALONE IN THE SCANNING AREA"); return frame

        x1,y1,x2,y2=map(int,boxes[0])
        self.set_stage(2,"success",f"One aligned face · {probabilities[0]:.2f} detector score")
        self.set_stage(3,"processing","Updating facial landmarks")
        landmarks=self.mesh_tracker.process(frame)
        FaceMeshTracker.draw(frame,landmarks)
        self.draw_tracking_box(frame,(x1,y1,x2,y2))
        if landmarks is None:
            self.set_stage(3,"failure","Face Mesh did not find landmarks")
            for i in range(4,7): self.set_stage(i,"pending","Waiting for mesh")
            self.set_stage(7,"failure","ACCESS DENIED · FACE NOT VERIFIED")
            self.state_text.emit("FACE DETECTED · FACIAL MESH NOT AVAILABLE"); return frame
        self.set_stage(3,"success",f"Tracking {len(landmarks)} real landmarks")
        self.set_stage(4,"processing","Generating 512-D embedding")
        embeddings=self.engine.embed_aligned([crops[0]])
        if not embeddings or embeddings[0].shape!=(512,) or not np.isfinite(embeddings[0]).all():
            self.set_stage(4,"failure","Invalid embedding output"); self.set_stage(5,"pending","Waiting")
            self.set_stage(6,"pending","Identity required"); self.set_stage(7,"failure","ACCESS DENIED"); return frame
        self.set_stage(4,"success","512-D embedding generated")
        self.set_stage(5,"processing","Comparing enrolled embeddings")
        cid,score=self.engine.identify(embeddings[0],self.gallery,self.threshold)
        box=tuple(map(int,boxes[0]))
        if not cid:
            self.candidate_id=None; self.candidate_box=None; self.candidate_streak=0
            self.unknown_streak=self.unknown_streak+1 if self._boxes_contiguous(self.unknown_box,box) else 1; self.unknown_box=box
            self.instruction_text.emit("We could not verify this identity. Please try again or contact bank staff.")
            self.set_stage(5,"failure","Identity did not meet the existing match threshold")
            if self.unknown_streak>=5: self.finish_access(False,"We could not verify your identity. Please try again or contact bank staff.")
            else: self.state_text.emit("IDENTITY NOT VERIFIED · PLEASE CONTACT BANK STAFF")
            return frame
        self.unknown_box=None; self.unknown_streak=0
        self.candidate_id,self.candidate_box,self.candidate_streak,stable_match=self._candidate_progress(self.candidate_id,self.candidate_box,self.candidate_streak,cid,box)
        self.set_stage(5,"processing",f"Confirming the same identity · {self.candidate_streak}/3")
        if not stable_match:
            self.instruction_text.emit("Keep looking at the camera while we verify your identity.")
            self.state_text.emit("VERIFYING YOUR IDENTITY · PLEASE HOLD STILL"); return frame
        self.match_id=cid; self.selected_id=cid; self.selected_box=box; self.selected_lost_since=None
        self.candidate_id=None; self.candidate_box=None; self.candidate_streak=0
        self.challenge=LivenessChallenge(tracker=self.mesh_tracker)
        self.set_stage(5,"success","Identity verified across consecutive frames")
        self.set_stage(6,"processing","Presence check started")
        self.set_stage(7,"processing","Waiting for the presence check")
        phrase={"BLINK BOTH EYES":"Please blink both eyes naturally, then open them.","TURN HEAD LEFT":"Please gently turn your head to your left.","TURN HEAD RIGHT":"Please gently turn your head to your right."}.get(self.challenge.challenge,"Keep your face centered and follow the instruction.")
        self.instruction_text.emit(phrase)
        self.state_text.emit("IDENTITY VERIFIED · FOLLOW THE INSTRUCTION ON SCREEN"); return frame

    @staticmethod
    def _boxes_contiguous(previous,current):
        if previous is None: return False
        ax1,ay1,ax2,ay2=previous; bx1,by1,bx2,by2=current
        area_a=max(1,(ax2-ax1)*(ay2-ay1)); area_b=max(1,(bx2-bx1)*(by2-by1))
        ix=max(0,min(ax2,bx2)-max(ax1,bx1))*max(0,min(ay2,by2)-max(ay1,by1))
        return ix/min(area_a,area_b)>=0.45

    @classmethod
    def _candidate_progress(cls,previous_id,previous_box,streak,candidate_id,box):
        stable=previous_id==candidate_id and cls._boxes_contiguous(previous_box,box)
        count=streak+1 if stable else 1
        return candidate_id,box,count,count>=3

    @staticmethod
    def _selected_face_event(face_count,matched_id,selected_id):
        if face_count>1: return "multiple"
        if face_count<1 or not matched_id: return "temporarily-lost"
        if matched_id!=selected_id: return "different-person"
        return "same-person"

    def draw_tracking_box(self,frame,box):
        x1,y1,x2,y2=box; color=(54,255,161); length=max(18,min(x2-x1,y2-y1)//5)
        for x,y,sx,sy in ((x1,y1,1,1),(x2,y1,-1,1),(x1,y2,1,-1),(x2,y2,-1,-1)):
            cv2.line(frame,(x,y),(x+sx*length,y),color,3,cv2.LINE_AA)
            cv2.line(frame,(x,y),(x,y+sy*length),color,3,cv2.LINE_AA)
        cv2.putText(frame,"FACE TRACKED",(x1,max(24,y1-10)),cv2.FONT_HERSHEY_SIMPLEX,0.65,color,2,cv2.LINE_AA)
        return frame
    def process_enrollment_frame(self, frame):
        crops,boxes,probabilities=self.engine.detect_and_align(frame)
        height,width=frame.shape[:2]
        if len(boxes)==1:
            if self.mesh_tracker is None: self.mesh_tracker=FaceMeshTracker()
            landmarks=self.mesh_tracker.process(frame)
            FaceMeshTracker.draw(frame,landmarks)
        if len(boxes)!=1:
            self.enroll_box=None; self.enroll_stable=0
            self.state_text.emit("NO FACE DETECTED · CENTER ONE FACE IN THE CAMERA" if not boxes else "MULTIPLE FACES · ONLY ONE PERSON SHOULD BE VISIBLE")
            return frame
        x1,y1,x2,y2=map(int,boxes[0]); face_w=x2-x1; face_h=y2-y1
        cv2.rectangle(frame,(x1,y1),(x2,y2),(54,230,162),2)
        crop=frame[max(0,y1):min(height,y2),max(0,x1):min(width,x2)]
        sharpness=cv2.Laplacian(crop,cv2.CV_64F).var() if crop.size else 0.0
        visible=(face_w>=100 and face_h>=100 and x1>=2 and y1>=2 and x2<width-2 and y2<height-2
                 and probabilities[0]>=0.95 and sharpness>=35.0 and landmarks is not None)
        if not visible:
            self.enroll_box=None; self.enroll_stable=0
            self.state_text.emit("FACE DETECTED · MOVE CLOSER, FACE FORWARD, AND HOLD STILL")
            return frame
        box=np.asarray(boxes[0],dtype=np.float32)
        if self.enroll_box is None:
            self.enroll_box=box; self.enroll_stable=1
        else:
            old=self.enroll_box; old_center=(old[:2]+old[2:])/2; center=(box[:2]+box[2:])/2
            scale=max(1.0,float((old[2]-old[0]+old[3]-old[1])/2))
            stable=np.linalg.norm(center-old_center)/scale<0.045 and abs((face_w*face_h)/max(1.0,(old[2]-old[0])*(old[3]-old[1]))-1)<0.12
            self.enroll_stable=self.enroll_stable+1 if stable else 1
            self.enroll_box=box
        if len(self.samples)>=SAMPLE_COUNT:
            self.state_text.emit(f"ENROLLMENT READY · {len(self.samples)}/{SAMPLE_COUNT} FACE SAMPLES · REVIEW DETAILS AND SAVE")
            return frame
        if self.enroll_stable<8:
            self.state_text.emit(f"FACE DETECTED · HOLD STILL · STABILITY {self.enroll_stable}/8")
            return frame
        if time.monotonic()-self.enroll_last_sample<1.2:
            self.state_text.emit(f"FACE STABLE · SAMPLE {len(self.samples)+1}/{SAMPLE_COUNT}")
            return frame
        vector=self.engine.embed_aligned([crops[0]])[0]
        if any(self.engine.cosine(vector,old)>0.9975 for old in self.samples):
            self.enroll_stable=0; self.enroll_box=None
            self.state_text.emit("DUPLICATE VIEW · TURN YOUR HEAD SLIGHTLY, THEN HOLD STILL")
            return frame
        self.samples.append(vector); self.enroll_last_sample=time.monotonic(); self.enroll_box=None; self.enroll_stable=0
        count=len(self.samples)
        self.enrollment_progress.emit(count,SAMPLE_COUNT)
        if count>=SAMPLE_COUNT: self.state_text.emit(f"ENROLLMENT READY · {count}/{SAMPLE_COUNT} FACE SAMPLES · REVIEW DETAILS AND SAVE")
        else: self.state_text.emit(f"SAMPLE {count}/{SAMPLE_COUNT} CAPTURED · TURN YOUR HEAD SLIGHTLY FOR THE NEXT VIEW")
        return frame

    state_text=Signal(str)
    challenge_text=Signal(str)
    instruction_text=Signal(str)
    identity_passed=Signal(str)
    access_result=Signal(bool,str,str)
    enrollment_progress=Signal(int,int)
    stage_update=Signal(int,str,str)

    def show_frame(self, frame):
        if getattr(self,"mode",None)=="recognize":
            frame=frame.copy(); h=frame.shape[0]
            y=int((time.monotonic()%2.4)/2.4*h)
            cv2.line(frame,(0,y),(frame.shape[1],y),(30,100,77),5,cv2.LINE_AA)
            cv2.line(frame,(0,y),(frame.shape[1],y),(60,255,170),1,cv2.LINE_AA)
        rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB); h,w,ch=rgb.shape
        q=QImage(rgb.data,w,h,ch*w,QImage.Format_RGB888).copy()
        self.preview.setPixmap(QPixmap.fromImage(q).scaled(self.preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def camera_error(self, text):
        self.status.setText("CAMERA UNAVAILABLE · CHECK PERMISSION OR CONNECTION, THEN RESTART")
        if getattr(self,"mode",None)=="recognize":
            self.set_stage(1,"failure","Camera initialization failed")
            self.set_stage(7,"failure","ACCESS DENIED · CAMERA REQUIRED")
        self.stop_camera()
        self.error(text)

    def scanner_processing_error(self,text):
        self.status.setText("SCANNER PROCESSING ERROR · RESTART CAMERA AFTER REVIEW")
        for index in range(2,7):
            current=self._stage_cache.get(index,())
            if current and current[0]=="processing":
                self.set_stage(index,"failure","Processing failed")
                break
        self.set_stage(7,"failure","ACCESS DENIED · VERIFICATION INCOMPLETE")
        self.stop_camera(); self.error(text)

    def _connect_recognition(self):
        self.state_text.connect(self.update_status); self.challenge_text.connect(self.update_status); self.instruction_text.connect(self.update_instruction); self.identity_passed.connect(self.show_access_granted)
        self.access_result.connect(self.show_access_result)
        self.enrollment_progress.connect(self.update_enrollment_progress)
        self.stage_update.connect(self.apply_stage)

    def set_stage(self,index,state,detail):
        value=(state,detail)
        if self._stage_cache.get(index)==value: return
        self._stage_cache[index]=value
        self.stage_update.emit(index,state,detail)

    def apply_stage(self,index,state,detail):
        if not hasattr(self,"stage_rows"): return
        mapping={1:1,2:1,3:1,4:2,5:2,6:3,7:4}; step=mapping.get(index)
        if step is None: return
        if index==2 and state=="success": self._set_customer_step(1,"success","Face positioned")
        current=step
        if index==3 and state=="success": current=2
        self._set_customer_step(current,state,detail)

    def _set_customer_step(self,step,state,detail):
        if not 1<=step<=len(self.stage_rows): return
        label,heading,number=self.stage_rows[step-1]
        for idx,(other,other_heading,other_number) in enumerate(self.stage_rows,1):
            if idx<step and other.text().startswith(("Waiting","IN PROGRESS")):
                other.setText("Complete"); other.setObjectName("stageSuccess")
        status={"pending":"Waiting","processing":"In progress","success":"Complete","failure":"Failed"}.get(state,state.title())
        if step==3 and state=="processing" and detail and "Follow the instruction" in detail: status="In progress"
        descriptions={1:"Look at the camera and remain alone in the frame.",2:"Keep looking at the camera while we verify your identity.",3:"Follow the instruction shown above.",4:"Wait for your result."}
        if state=="success": descriptions[step]="Completed"
        elif state=="failure": descriptions[step]="Please follow the instruction or ask bank staff for help."
        label.setText(f"{status} · {descriptions[step]}")
        label.setObjectName(f"stage{state.title()}"); number.setObjectName(f"stageNumber{state.title()}")
        label.style().unpolish(label); label.style().polish(label); number.style().unpolish(number); number.style().polish(number)
        if hasattr(self,"customer_progress"):
            complete=sum(1 for row,_,_ in self.stage_rows if row.text().startswith("Complete"))
            self.customer_progress.setValue(complete)

    def update_status(self,text):
        if hasattr(self,"status"): self.status.setText(text)

    def update_instruction(self,text):
        if hasattr(self,"customer_instruction"): self.customer_instruction.setText(text)

    def update_enrollment_progress(self,count,total):
        self.progress.setText(f"AUTOMATIC SAMPLES · {count}/{total} · " + ("All samples captured. Review the customer details and save." if count>=total else "Move your head slightly when prompted; keep your face clear and steady."))

        self.sample_bar.setValue(count)
        self.save_button.setEnabled(count>=ENROLL_SAMPLE_TARGET)

    def open_customer(self, cid):
        if not self.access_authorized or cid!=self.match_id: return
        self.stop_camera(); self.customer_id=cid
        if not self.db.customer(cid): return self.error("Customer record is no longer available.")
        self.show_customer()

    def show_access_granted(self,cid):
        if not self.access_authorized or cid!=self.match_id: return
        self.show_access_result(True,cid,"Identity and physical presence verified.")

    def finish_access(self,granted,message):
        if self.result_active: return
        self.result_active=True
        if granted:
            self.access_authorized=True
            self.set_stage(7,"success","Identity and presence checks passed")
            self.access_result.emit(True,self.match_id or "",message)
        else:
            self.access_authorized=False
            self.set_stage(7,"failure","Access denied")
            self.access_result.emit(False,self.match_id or "",message)

    def show_access_result(self,granted,cid,message):
        if self.result_deadline is not None: return
        if granted and (not self.access_authorized or not cid or cid!=self.match_id): return
        customer=self.db.customer(cid) if granted else None
        if granted and not customer:
            self.access_authorized=False; granted=False; cid=""
            message="Customer record is unavailable. Please contact bank staff."
        self.result_active=True; self.result_deadline=time.monotonic()+30
        self.stop_camera()
        l,_=self.page("IDENTITY CHECK","VERIFICATION COMPLETE")
        l.addStretch(1)
        result=QLabel("ACCESS GRANTED" if granted else "ACCESS DENIED"); result.setAlignment(Qt.AlignCenter)
        result.setObjectName("accessGranted" if granted else "accessDenied"); l.addWidget(result)
        if granted:
            name=QLabel(customer["full_name"]); name.setObjectName("accessCustomerName"); name.setAlignment(Qt.AlignCenter); l.addWidget(name)
        detail=QLabel(message if granted else f"{message}\nPlease contact bank staff for assistance.")
        detail.setWordWrap(True); detail.setAlignment(Qt.AlignCenter); detail.setObjectName("accessResultDetail"); l.addWidget(detail)
        timer=QLabel("This result will remain on screen. Choose an action when ready."); timer.setAlignment(Qt.AlignCenter); l.addWidget(timer)
        l.addStretch(1)
        if granted:
            button=self.button("CONTINUE",lambda:self.open_customer(cid)); button.setMinimumHeight(60); l.addWidget(button)
        else:
            button=self.button("TRY AGAIN",self.show_kiosk); button.setMinimumHeight(60); l.addWidget(button)
        if granted: self.result_action=button
        else: self.result_action=button
        self.result_customer_id=cid if granted else None

    def show_customer(self):
        c=self.db.customer(self.customer_id)
        if c is None: return self.show_kiosk()
        l,_=self.page(f"WELCOME, {c['full_name'].upper()}",f"IDENTITY VERIFIED · CUSTOMER {c['customer_id']}")
        balance=QFrame(); balance.setObjectName("balancePanel"); balance_layout=QVBoxLayout(balance)
        balance_layout.setContentsMargins(20,16,20,16); balance_layout.setSpacing(4)
        balance_layout.addWidget(QLabel("AVAILABLE SIMULATED BALANCE"))
        amount=QLabel(money(c["balance_cents"])); amount.setObjectName("balanceAmount"); balance_layout.addWidget(amount)
        l.addWidget(balance); l.addWidget(QLabel("Choose a service. All transactions on this kiosk are simulated."))
        for label,fn in (("Check balance and recent transactions",self.show_transactions),
                         ("Simulated cash withdrawal",self.withdraw),
                         ("Request staff assistance",self.assistance),("Logout",self.customer_logout)):
            l.addWidget(self.button(label,fn))

    def show_transactions(self):
        c=self.db.customer(self.customer_id)
        if c is None: return self.show_kiosk()
        rows=self.banking.transactions(self.customer_id)
        l,_=self.page("ACCOUNT ACTIVITY","SIMULATED TRANSACTION HISTORY")
        balance=QLabel(f"AVAILABLE BALANCE  {money(c['balance_cents'])}"); balance.setObjectName("balanceAmount"); l.addWidget(balance)
        if not rows: l.addWidget(QLabel("No simulated transactions yet."))
        table=QTableWidget(len(rows),5); table.setHorizontalHeaderLabels(("DATE","DESCRIPTION","TYPE","AMOUNT","STATUS"))
        table.setEditTriggers(QAbstractItemView.NoEditTriggers); table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setWordWrap(True); table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for row_index,transaction in enumerate(rows):
            kind=str(transaction["kind"]); normalized_kind=kind.upper().removeprefix("SIMULATED ")
            credit=normalized_kind.startswith(("DEPOSIT","CREDIT"))
            direction="CREDIT" if credit else "DEBIT"
            description=normalized_kind.title()
            values=(transaction["created_at"][:16].replace("T"," "),description,direction,
                    money(transaction["amount_cents"]),"COMPLETED · SIMULATED")
            for column,value in enumerate(values):
                cell=QTableWidgetItem(value)
                if column==3: cell.setTextAlignment(Qt.AlignRight|Qt.AlignVCenter)
                if column==2: cell.setForeground(QColor("#55ffc0" if credit else "#ffb19f"))
                table.setItem(row_index,column,cell)
        table.resizeRowsToContents(); table.setMinimumHeight(min(440,max(110,table.verticalHeader().defaultSectionSize()*(len(rows)+1))))
        l.addWidget(table,1); l.addWidget(self.button("Back to banking services",self.show_customer))

    def withdraw(self):
        amount,ok=QInputDialog.getDouble(self,"Simulated withdrawal","Amount in rupees (₹):",20,0.01,10000000,2)
        if not ok: return
        amount_paise=round(amount*100); current_balance=self.banking.balance(self.customer_id)
        if amount_paise>current_balance:
            return self.error(f"That amount is above the available balance of {money(current_balance)}. Enter a smaller amount.")
        answer=QMessageBox.question(self,"Confirm simulated withdrawal",
            f"Withdraw {money(amount_paise)} from the simulated account?\n\nNo real money will be moved.",
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)
        if answer!=QMessageBox.Yes: return
        try: balance=self.banking.withdraw(self.customer_id,amount_paise)
        except Exception as e: return self.error(str(e))
        self.message("Simulated withdrawal complete",
            f"{money(amount_paise)} was recorded as a simulated debit.\nNew available balance: {money(balance)}")
        self.show_customer()
    def assistance(self):
        self.banking.request_assistance(self.customer_id)
        self.message("Staff assistance requested","Your request was saved on this kiosk. Please wait for a staff member.")

    def customer_logout(self): self.customer_id=None; self.show_kiosk()
    def stop_camera(self):
        if self.worker and self.worker.isRunning(): self.worker.stop()
        self.worker=None
        if self.challenge:
            try: self.challenge.close()
            except Exception: pass
            self.challenge=None
        if self.mesh_tracker:
            try: self.mesh_tracker.close()
            except Exception: pass
            self.mesh_tracker=None
    def stop_and_admin(self): self.stop_camera(); self.show_admin()
    def logout(self): self.admin=False; self.show_kiosk()
    def closeEvent(self,event): self.stop_camera(); event.accept()


def run_ui(db,key,engine,threshold,camera_index):
    app=QApplication.instance() or QApplication([])
    from .styles import STYLE
    app.setStyleSheet(STYLE)
    window=Window(db,key,engine,threshold,camera_index)
    window._connect_recognition(); window.show()
    return app.exec()

