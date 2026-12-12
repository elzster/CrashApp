from .app import db


class crashdata(db.Model):
    __tablename__ = "crash"

    id = db.Column(db.Integer, primary_key=True)
    cartodbid = db.Column(db.Integer)
    on_street_name = db.Column(db.Text)
    cross_street_name = db.Column(db.Text)
    date_time = db.Column(db.Text)
    latitude = db.Column(db.Text)
    longitude = db.Column(db.Text)
    borough = db.Column(db.Text)
    zip_code = db.Column(db.Integer)
    socrata_id = db.Column(db.Integer)
    number_of_cyclist_injured = db.Column(db.Integer)
    number_of_cyclist_killed = db.Column(db.Integer)
    number_of_motorist_injured = db.Column(db.Integer)
    number_of_motorist_killed = db.Column(db.Integer)
    number_of_pedestrian_injured = db.Column(db.Integer)
    number_of_pedestrian_killed = db.Column(db.Integer)
    number_of_persons_injured = db.Column(db.Integer)
    number_of_persons_killed = db.Column(db.Integer)
    contributing_factors = db.Column(db.Text)
    vehicle_types = db.Column(db.Text)

    def __repr__(self):
        return f"<Crash id={self.id!r} borough={self.borough!r} date_time={self.date_time!r}>"
