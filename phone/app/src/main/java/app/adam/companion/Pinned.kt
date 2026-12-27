package app.adam.companion

import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager
import okhttp3.OkHttpClient

fun fingerprint(bytes: ByteArray): String =
    MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

/** Trusts exactly one certificate: the one whose fingerprint came with the pairing code. */
class PinnedTrust(private val expected: String) : X509TrustManager {
    override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
        val shown = chain?.firstOrNull() ?: throw CertificateException("no certificate")
        if (fingerprint(shown.encoded) != expected) {
            throw CertificateException("this is not the laptop you paired with")
        }
    }

    override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) =
        throw CertificateException("not used")

    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
}

fun OkHttpClient.Builder.pinnedTo(cert: String): OkHttpClient.Builder {
    val trust = PinnedTrust(cert)
    val context = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), null) }
    // The fingerprint identifies the laptop, so its changing address needs no name check.
    return sslSocketFactory(context.socketFactory, trust).hostnameVerifier { _, _ -> true }
}
